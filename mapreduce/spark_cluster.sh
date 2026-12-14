#!/usr/bin/env bash
# Starts a Spark standalone cluster on one machine: 1 master + N worker processes
# (each worker: 1 core, 768 MB). Usage: bash spark_cluster.sh start|add|stop
export SPARK_HOME=${SPARK_HOME:-$(python3 -c "import pyspark,os;print(os.path.dirname(pyspark.__file__))")}
LOGS=${LOGS:-/tmp/spark}; mkdir -p $LOGS
case "$1" in
  start) nohup $SPARK_HOME/bin/spark-class org.apache.spark.deploy.master.Master --host 127.0.0.1 --port 7077 --webui-port 8080 > $LOGS/master.log 2>&1 &
         sleep 8 ;;
  add)   i=$2; nohup $SPARK_HOME/bin/spark-class org.apache.spark.deploy.worker.Worker spark://127.0.0.1:7077 \
           --host 127.0.0.1 --cores 1 --memory 768m --webui-port $((8080+i)) --work-dir $LOGS/w$i > $LOGS/worker$i.log 2>&1 &
         sleep 8 ;;
  stop)  pkill -f org.apache.spark.deploy ;;
esac
