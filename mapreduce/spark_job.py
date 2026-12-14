"""Part V - top-20 requested paths with the MapReduce model on a Spark standalone cluster.

  MAP     flatMap(mapper.map_line)   -> (path, 1) for every request line
  SHUFFLE+REDUCE reduceByKey(add)    -> (path, total)   (map-side combine, then
                                        a shuffle so each key lands on one reducer)
  TOP-20  takeOrdered(20, -count)

The job is submitted to a standalone master (spark://host:7077); each worker
process hosts one executor, so with 2 workers the map and reduce tasks are
spread over 2 executor JVMs on different worker processes.

Usage: spark-submit --master spark://127.0.0.1:7077 --py-files mapper.py \
                    spark_job.py ../log.txt --workers 2 [--hold 25]
"""
import argparse, json, os, sys, time
from operator import add
from pyspark.sql import SparkSession

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mapper

ROLL = "FA22-BCS-101"

ap = argparse.ArgumentParser()
ap.add_argument("log")
ap.add_argument("--workers", type=int, required=True)
ap.add_argument("--partitions", type=int, default=8)
ap.add_argument("--hold", type=float, default=0, help="keep the app alive N s after timing (for UI screenshots)")
ap.add_argument("--out", default=None)
a = ap.parse_args()

t_start = time.perf_counter()
spark = SparkSession.builder.appName(f"top20-paths-{ROLL}-{a.workers}w").getOrCreate()
sc = spark.sparkContext
# wait until all requested executors have registered before timing the job
while len(sc._jsc.sc().statusTracker().getExecutorInfos()) - 1 < a.workers:
    time.sleep(0.2)

t0 = time.perf_counter()
counts = (sc.textFile(os.path.abspath(a.log), minPartitions=a.partitions)
            .flatMap(mapper.map_line)          # MAP: (path, 1)
            .reduceByKey(add, numPartitions=a.workers * 2))  # REDUCE: sum per path
top = counts.takeOrdered(20, key=lambda kv: (-kv[1], kv[0]))
elapsed = time.perf_counter() - t0
total_with_startup = time.perf_counter() - t_start

executors = [e.host() + ":" + str(e.port()) for e in sc._jsc.sc().statusTracker().getExecutorInfos()]
print(f"\nworkers={a.workers} job time {elapsed:.2f}s (incl. app start {total_with_startup:.2f}s), executors={executors}")
for p, c in top:
    print(f"{p}\t{c}")

metrics = {"roll": ROLL, "workers": a.workers, "elapsed_seconds": round(elapsed, 2),
           "top_path": top[0][0], "top_count": top[0][1]}
out = a.out or os.path.join(os.path.dirname(os.path.abspath(__file__)), f"mapreduce_metrics_{a.workers}w.json")
json.dump(metrics, open(out, "w"), indent=2)
with open(os.path.join(os.path.dirname(out), "top20_paths.txt"), "w") as f:
    f.write("".join(f"{p}\t{c}\n" for p, c in top))
with open(os.path.join(os.path.dirname(out), "mapreduce_runs.csv"), "a") as f:
    f.write(f"{a.workers},{elapsed:.3f},{total_with_startup:.3f}\n")
if a.hold:
    time.sleep(a.hold)
spark.stop()
