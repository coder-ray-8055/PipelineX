// Run in mongosh --nodb. Credentials are read from mounted secret files.
const fs = require('fs')
const rootPassword = fs.readFileSync('/run/secrets/mongo_root_password', 'utf8').trim()
const appPassword = fs.readFileSync('/run/secrets/mongo_app_password', 'utf8').trim()
const databaseName = process.env.PIPELINEX_DATABASE
if (!/^pipelinex_[a-zA-Z0-9_-]{1,48}$/.test(databaseName) ||
    rootPassword.length < 24 || appPassword.length < 24 || rootPassword === appPassword) {
  throw new Error('Configure independent strong MongoDB credentials and a dedicated database')
}
const rootUri = 'mongodb://pipelinex_root:' + encodeURIComponent(rootPassword) +
  '@mongo:27017/admin?directConnection=true&serverSelectionTimeoutMS=2000'
let admin
for (let attempt = 0; attempt < 60; attempt++) {
  try {
    admin = new Mongo(rootUri).getDB('admin')
    if (admin.runCommand({ping: 1}).ok) break
  } catch (_) { admin = null }
  sleep(1000)
}
if (!admin) throw new Error('Authenticated MongoDB startup timed out')
let status
try { status = admin.runCommand({replSetGetStatus: 1}) }
catch (error) {
  if (error.code !== 94) throw new Error('Replica-set status unavailable')
  status = {code: 94}
}
if (status.code === 94) {
  const initiated = admin.runCommand({replSetInitiate: {_id: 'pipelinex', members: [{_id: 0, host: 'mongo:27017'}]}})
  if (!initiated.ok) throw new Error('Replica-set initialization failed')
} else if (!status.ok) {
  throw new Error('Replica-set status unavailable')
}
let primary = false
for (let attempt = 0; attempt < 60; attempt++) {
  if (admin.runCommand({hello: 1}).isWritablePrimary) { primary = true; break }
  sleep(1000)
}
if (!primary) throw new Error('MongoDB primary startup timed out')
const config = admin.runCommand({replSetGetConfig: 1}).config
if (config._id !== 'pipelinex' || config.members.length !== 1 || config.members[0].host !== 'mongo:27017') {
  throw new Error('Unexpected existing replica-set configuration')
}
const app = admin.getSiblingDB(databaseName)
if (!app.getUser('pipelinex_app')) {
  try {
    app.createUser({user: 'pipelinex_app', pwd: appPassword, roles: [
      {role: 'readWrite', db: databaseName}, {role: 'dbAdmin', db: databaseName}
    ]})
  } catch (_) { throw new Error('Application database user creation failed') }
}
try {
  const connection = new Mongo('mongodb://pipelinex_app:' + encodeURIComponent(appPassword) +
    '@mongo:27017/' + databaseName + '?replicaSet=pipelinex&serverSelectionTimeoutMS=5000')
  if (!connection.getDB(databaseName).runCommand({ping: 1}).ok) throw new Error('Invalid credential')
} catch (_) { throw new Error('Application credential validation failed') }
print('Replica set and application database ready')
