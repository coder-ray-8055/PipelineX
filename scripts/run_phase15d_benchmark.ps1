param(
    [ValidateSet('workflows','mongo')][string]$Mode = 'workflows',
    [ValidatePattern('^[a-z0-9-]+$')][string]$Series = 'before',
    [string]$MongoExecutable = 'C:/Program Files/MongoDB/Server/8.2/bin/mongod.exe',
    [int[]]$Sizes = @(1000,10000,50000,100000),
    [switch]$Load
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root 'backend/.venv/Scripts/python.exe'
$report = New-Item -ItemType Directory -Force (Join-Path $root 'storage/datasets/phase15d')
$nonce = [guid]::NewGuid().ToString('N').Substring(0,8)
$dbpath = New-Item -ItemType Directory -Path (Join-Path $root "storage/database/phase15d-$Series-$nonce")
$private = New-Item -ItemType Directory -Path (Join-Path $report.FullName "private-$Series-$Mode-$nonce")
$listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback,0)
$listener.Start()
$port = $listener.LocalEndpoint.Port
$listener.Stop()
$arguments = @('--dbpath',('"'+$dbpath.FullName+'"'),'--replSet','pipelinex15d','--bind_ip','127.0.0.1','--port',"$port",'--logpath',('"'+(Join-Path $dbpath.FullName 'mongo.log')+'"'))
$process = Start-Process -FilePath $MongoExecutable -ArgumentList $arguments -WindowStyle Hidden -PassThru
Push-Location $root
try {
    $env:PIPELINEX_MONGO_URI = "mongodb://127.0.0.1:$port/?replicaSet=pipelinex15d"
    $env:PIPELINEX_DATABASE = "pipelinex_15d_$nonce"
    $env:DATASET_STORAGE = $private.FullName
    $env:BACKEND_CORS_ORIGINS = 'http://localhost:5173,http://127.0.0.1:5173'
    $env:PIPELINEX_LOCAL_HTTP = '0'
    $env:PIPELINEX_ENV = 'development'
    $env:ASSISTANT_EXTERNAL_ENABLED = 'false'
    $env:ASSISTANT_API_KEY = ''
    & $python -c "from pymongo import MongoClient; import sys; p=sys.argv[1]; c=MongoClient('mongodb://127.0.0.1:'+p+'/?directConnection=true',serverSelectionTimeoutMS=15000); print(c.admin.command('replSetInitiate',{'_id':'pipelinex15d','members':[{'_id':0,'host':'127.0.0.1:'+p}]}).get('ok'))" $port
    if ($LASTEXITCODE -ne 0) { throw 'Replica-set initialization failed' }
    $output = Join-Path $report.FullName "$Mode-$Series.json"
    if ($Mode -eq 'workflows') {
        & $python -m scripts.benchmark_phase15d_workflows $output --sizes @Sizes
    } else {
        if ($Load) { & $python -m scripts.benchmark_phase15d_mongo $output --load }
        else { & $python -m scripts.benchmark_phase15d_mongo $output }
    }
    $exitCode = $LASTEXITCODE
} finally {
    if (!$process.HasExited) {
        Stop-Process -Id $process.Id
        $process.WaitForExit(10000) | Out-Null
    }
    Pop-Location
}
exit $exitCode
