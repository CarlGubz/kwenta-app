// Kuwenta on Azure: a starting point. Review SKUs, regions and networking before production.
//
//   az group create -n kuwenta-dev -l southeastasia
//   az deployment group create -g kuwenta-dev -f infra/main.bicep \
//     -p prefix=kuwenta pgAdminPassword=<strong-password> authSecret=<long-random> \
//        apiImage=<registry>/kuwenta-api:tag workerImage=<registry>/kuwenta-worker:tag
//
// Creates: Log Analytics, Container Apps environment, Storage (private blob container),
// PostgreSQL Flexible Server, Document Intelligence, and Container Apps for API + worker.
// Azure OpenAI is not created here (model access varies by subscription and region);
// pass its endpoint/key/deployment as parameters.

param location string = resourceGroup().location
param prefix string = 'kuwenta'
@secure()
param pgAdminPassword string
@secure()
param authSecret string
param apiImage string
param workerImage string
param corsOrigins string = 'https://app.example.com'
param aoaiEndpoint string = ''
@secure()
param aoaiKey string = ''
param aoaiDeployment string = ''

var suffix = uniqueString(resourceGroup().id)
var storageName = toLower('${take(prefix, 10)}st${take(suffix, 8)}')

resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: '${prefix}-logs'
  location: location
  properties: { sku: { name: 'PerGB2018' }, retentionInDays: 30 }
}

resource env 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: '${prefix}-env'
  location: location
  properties: {
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: {
        customerId: logs.properties.customerId
        sharedKey: logs.listKeys().primarySharedKey
      }
    }
  }
}

resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: storageName
  location: location
  sku: { name: 'Standard_LRS' }
  kind: 'StorageV2'
  properties: {
    allowBlobPublicAccess: false
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
  }
}

resource blobService 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = {
  parent: storage
  name: 'default'
}

resource documents 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobService
  name: 'documents'
  properties: { publicAccess: 'None' }
}

resource pg 'Microsoft.DBforPostgreSQL/flexibleServers@2023-12-01-preview' = {
  name: '${prefix}-pg-${take(suffix, 6)}'
  location: location
  sku: { name: 'Standard_B1ms', tier: 'Burstable' }
  properties: {
    version: '16'
    administratorLogin: 'kuwentaadmin'
    administratorLoginPassword: pgAdminPassword
    storage: { storageSizeGB: 32 }
    backup: { backupRetentionDays: 7, geoRedundantBackup: 'Disabled' }
    highAvailability: { mode: 'Disabled' }
  }
}

resource pgDb 'Microsoft.DBforPostgreSQL/flexibleServers/databases@2023-12-01-preview' = {
  parent: pg
  name: 'kuwenta'
}

// Lets Azure services (Container Apps) reach the server. Replace with VNet integration for production.
resource pgFirewall 'Microsoft.DBforPostgreSQL/flexibleServers/firewallRules@2023-12-01-preview' = {
  parent: pg
  name: 'AllowAzureServices'
  properties: { startIpAddress: '0.0.0.0', endIpAddress: '0.0.0.0' }
}

resource docintel 'Microsoft.CognitiveServices/accounts@2024-10-01' = {
  name: '${prefix}-docintel-${take(suffix, 6)}'
  location: location
  kind: 'FormRecognizer'
  sku: { name: 'S0' }
  properties: { customSubDomainName: '${prefix}-docintel-${take(suffix, 6)}', publicNetworkAccess: 'Enabled' }
}

var dbUrl = 'postgresql+psycopg://kuwentaadmin:${pgAdminPassword}@${pg.properties.fullyQualifiedDomainName}:5432/kuwenta?sslmode=require'
var blobConn = 'DefaultEndpointsProtocol=https;AccountName=${storage.name};AccountKey=${storage.listKeys().keys[0].value};EndpointSuffix=${environment().suffixes.storage}'

var secrets = [
  { name: 'database-url', value: dbUrl }
  { name: 'blob-conn', value: blobConn }
  { name: 'auth-secret', value: authSecret }
  { name: 'docintel-key', value: docintel.listKeys().key1 }
  { name: 'aoai-key', value: empty(aoaiKey) ? 'unset' : aoaiKey }
]

var backendEnv = [
  { name: 'DATABASE_URL', secretRef: 'database-url' }
  { name: 'STORAGE_BACKEND', value: 'azure' }
  { name: 'BLOB_CONNECTION_STRING', secretRef: 'blob-conn' }
  { name: 'BLOB_CONTAINER', value: 'documents' }
  { name: 'AUTH_SECRET', secretRef: 'auth-secret' }
  { name: 'DOCINTEL_ENDPOINT', value: docintel.properties.endpoint }
  { name: 'DOCINTEL_KEY', secretRef: 'docintel-key' }
  { name: 'AOAI_ENDPOINT', value: aoaiEndpoint }
  { name: 'AOAI_KEY', secretRef: 'aoai-key' }
  { name: 'AOAI_DEPLOYMENT', value: aoaiDeployment }
  { name: 'CORS_ORIGINS', value: corsOrigins }
]

resource api 'Microsoft.App/containerApps@2024-03-01' = {
  name: '${prefix}-api'
  location: location
  properties: {
    managedEnvironmentId: env.id
    configuration: {
      secrets: secrets
      ingress: { external: true, targetPort: 8000, transport: 'auto' }
    }
    template: {
      containers: [
        {
          name: 'api'
          image: apiImage
          resources: { cpu: json('0.5'), memory: '1Gi' }
          env: backendEnv
          probes: [
            { type: 'Liveness', httpGet: { path: '/health', port: 8000 }, periodSeconds: 30 }
          ]
        }
      ]
      scale: { minReplicas: 0, maxReplicas: 3 }
    }
  }
}

resource worker 'Microsoft.App/containerApps@2024-03-01' = {
  name: '${prefix}-worker'
  location: location
  properties: {
    managedEnvironmentId: env.id
    configuration: { secrets: secrets }
    template: {
      containers: [
        {
          name: 'worker'
          image: workerImage
          resources: { cpu: json('0.5'), memory: '1Gi' }
          env: backendEnv
        }
      ]
      scale: { minReplicas: 1, maxReplicas: 3 }
    }
  }
}

output apiUrl string = 'https://${api.properties.configuration.ingress.fqdn}'
output docintelEndpoint string = docintel.properties.endpoint
