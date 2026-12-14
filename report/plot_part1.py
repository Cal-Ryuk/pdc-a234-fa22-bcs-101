import csv, statistics, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
rows=list(csv.DictReader(open("results.csv")))
def med(mode,n): return statistics.median(float(r["elapsed_seconds"]) for r in rows if r["mode"]==mode and int(r["workers"])==n)
W=[1,2,4,8]; dp=[med("data_parallel",n) for n in W]; th=[med("threaded",n) for n in W]
with open("report/part1_table.csv","w") as f:
    f.write("workers,dp_s,dp_speedup,th_s,th_speedup\n")
    for n,a,b in zip(W,dp,th): f.write(f"{n},{a:.3f},{dp[0]/a:.2f},{b:.3f},{th[0]/b:.2f}\n")
fig,ax=plt.subplots(1,2,figsize=(9,3.2))
ax[0].plot(W,dp,"o-",label="multiprocessing (data-parallel)",color="#2a6fdb"); ax[0].plot(W,th,"s-",label="threading (same code)",color="#d9534f")
ax[0].set_xlabel("workers N"); ax[0].set_ylabel("wall-clock (s, median of 5)"); ax[0].set_xticks(W); ax[0].legend(fontsize=8); ax[0].grid(alpha=.3); ax[0].set_ylim(0)
ax[1].plot(W,[dp[0]/x for x in dp],"o-",color="#2a6fdb",label="multiprocessing"); ax[1].plot(W,[th[0]/x for x in th],"s-",color="#d9534f",label="threading")
ax[1].plot(W,W,"--",color="gray",label="ideal linear"); ax[1].set_xlabel("workers N"); ax[1].set_ylabel("speedup vs N=1"); ax[1].set_xticks(W); ax[1].legend(fontsize=8); ax[1].grid(alpha=.3)
plt.tight_layout(); plt.savefig("report/fig/part1_speedup.png",dpi=160)
# pipeline gantt
tr=list(csv.DictReader(open("pipeline_trace.csv")))
fig,ax=plt.subplots(figsize=(9,2.2)); cols={"parse":"#2a6fdb","filter":"#f0ad4e","aggregate":"#5cb85c"}; ys={"parse":2,"filter":1,"aggregate":0}
for r in tr:
    s,e=float(r["start_s"]),float(r["end_s"]); st=r["stage"]
    ax.broken_barh([(s,e-s)],(ys[st]-.4,.8),color=cols[st],edgecolor="white",lw=.4)
    if int(r["chunk"])%10==0: ax.text(s,ys[st],r["chunk"],fontsize=6,va="center")
ax.set_yticks([2,1,0]); ax.set_yticklabels(["Parse proc","Filter proc","Aggregate proc"]); ax.set_xlabel("time since start (s)  — numbers = chunk index (10,000 lines each)")
ax.set_title("Pipeline trace: the three stage processes work on different chunks at the same time",fontsize=9); plt.tight_layout(); plt.savefig("report/fig/part1_pipeline_trace.png",dpi=160)
print(open("report/part1_table.csv").read())
# overlap check: fraction of filter time overlapping with parse time
def iv(st): return [(float(r["start_s"]),float(r["end_s"]),int(r["chunk"])) for r in tr if r["stage"]==st]
P,F,A=iv("parse"),iv("filter"),iv("aggregate")
ex=[(a,f,p) for a in A for f in F for p in P if max(a[0],f[0],p[0])<min(a[1],f[1],p[1])]
print("instants where all 3 stages busy:",len(ex), ex[:3])
