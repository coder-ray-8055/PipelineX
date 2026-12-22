"""Measure owner-scoped Mongo job-history reads using deterministic synthetic records."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import json
import os
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from scripts.benchmark_phase15d import Meter, environment
from scripts.benchmark_phase15d_workflows import Benchmark


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--repeats",type=int,default=30)
    parser.add_argument("--load",action="store_true",help="Also measure 100 owner-filtered requests at each concurrency level.")
    options=parser.parse_args()
    root=(Path(__file__).resolve().parents[1]/"storage"/"datasets"/"phase15d").resolve()
    if not options.output.resolve().is_relative_to(root) or not os.environ.get("PIPELINEX_DATABASE","").startswith("pipelinex_15d_"):
        raise ValueError("Use an isolated phase15d database and output.")
    from backend.database.connection import database,close
    from backend.database.migrations import migrate
    from backend.database.repository import now
    from backend.tests.conftest import make_actor
    db=database()
    migrate(db)
    try:
        actors=[]
        stamp=now()
        for index in range(2):
            owner,project,headers=make_actor(db)
            datasets=[uuid4().hex for _ in range(50)]
            db.datasets.insert_many([{"_id":key,"owner_id":owner,"project_id":project,"status":"deleted" if i%9==0 else "active","created_at":stamp} for i,key in enumerate(datasets)])
            db.jobs.insert_many([{"_id":uuid4().hex,"owner_id":owner,"project_id":project,"dataset_id":datasets[i%50],
                "status":"succeeded","request_id":uuid4().hex,"created_at":stamp+timedelta(milliseconds=i),
                "kind":"automl","configuration":{"synthetic":"x"*10000}} for i in range(2000)])
            actors.append((owner,project,headers))
        owner,project,headers=actors[0]
        bench=Benchmark(db,options.output)
        bench.headers=headers
        expected={}
        report={"environment":environment(),"jobs_per_owner":2000,"datasets_per_owner":50,"measurements":[],"query_plans":{}}
        for path,query in [("/api/jobs",{"owner_id":owner}),(f"/api/projects/{project}/jobs",{"owner_id":owner,"project_id":project})]:
            key="global" if path=="/api/jobs" else "project"
            plan=db.command("explain",{"find":"jobs","filter":query,"sort":{"created_at":-1},"limit":50},verbosity="executionStats")
            stats=plan["executionStats"]
            report["query_plans"][key]={"keys_examined":stats["totalKeysExamined"],"docs_examined":stats["totalDocsExamined"],"n_returned":stats["nReturned"],"execution_ms":stats["executionTimeMillis"],"winning_plan":plan["queryPlanner"]["winningPlan"]}
            for _ in range(3):
                expected[key]=bench.request("GET",path)
            assert len(expected[key])==44 and all(item["project_id"]==project for item in expected[key])
            for iteration in range(options.repeats):
                with Meter() as meter:
                    result=bench.request("GET",path)
                assert result==expected[key]
                report["measurements"].append({"scope":key,"iteration":iteration,**meter.result(),"returned":len(result)})
        if options.load:
            clients=[]
            for _, project_id, credentials in actors:
                client=Benchmark(db,options.output)
                client.headers=credentials
                clients.append((client, project_id, client.request("GET","/api/jobs")))

            def operation(index):
                client, project_id, saved=clients[index%2]
                started=perf_counter()
                result=client.request("GET","/api/jobs")
                duration=perf_counter()-started
                assert result==saved and all(item["project_id"]==project_id for item in result)
                return duration

            load=[]
            for concurrent in (1,3,8):
                with Meter() as meter, ThreadPoolExecutor(max_workers=concurrent) as pool:
                    times=sorted(pool.map(operation,range(100)))
                load.append({"concurrency":concurrent,"requests":len(times),"p50_ms":times[49]*1000,
                    "p95_ms":times[94]*1000,"p99_ms":times[98]*1000,"throughput_per_second":len(times)/meter.seconds,
                    **meter.result()})
            report["load"]=load
        options.output.parent.mkdir(parents=True,exist_ok=True)
        options.output.write_text(json.dumps(report,indent=2,default=str),encoding="utf-8")
    finally:
        close()


if __name__=="__main__":
    main()
