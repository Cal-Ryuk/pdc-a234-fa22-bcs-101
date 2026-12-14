import csv, json, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
R="gpu/results/"
m={v:json.load(open(R+f"kernel_metrics_{v}.json")) for v in ("naive","optimized","async")}
s=json.load(open(R+"async_vs_sync.json"))
fig,ax=plt.subplots(1,2,figsize=(9,2.9),gridspec_kw={"width_ratios":[1,1.35]})
lab=["naive\n(global mem)","optimized\n(shared mem)","async\n(4 bands, compute)"]; vals=[m["naive"]["kernel_ms"],m["optimized"]["kernel_ms"],m["async"]["kernel_ms"]]
b=ax[0].bar(lab,vals,color=["#d9534f","#2a6fdb","#5cb85c"]); ax[0].set_ylabel("kernel_ms (avg of 50)"); ax[0].set_title("Compute-only kernel time, Tesla T4",fontsize=9)
for r,v,sp in zip(b,vals,[1,m["optimized"]["speedup_vs_naive"],m["async"]["speedup_vs_naive"]]): ax[0].text(r.get_x()+r.get_width()/2,v+0.03,f"{v:.2f} ms\n×{sp:.2f}",ha="center",fontsize=8)
ax[0].set_ylim(0,2.5); ax[0].tick_params(labelsize=7.5)
tl=list(csv.DictReader(open(R+"async_timeline.csv"))); col={"H2D":"#f0ad4e","kernel":"#2a6fdb","D2H":"#9b59b6"}
for r in tl:
    y=3-int(r["stream"]); a,e=float(r["start_ms"]),float(r["end_ms"]); ax[1].broken_barh([(a,e-a)],(y-.35,.7),color=col[r["op"]],edgecolor="white")
ax[1].broken_barh([(0,s["sync_ms"])],(-1.35,.7),color="#999999"); ax[1].text(s["sync_ms"]/2,-1,f"synchronous copy→kernel→copy: {s['sync_ms']:.2f} ms",ha="center",va="center",fontsize=7.5,color="white")
ax[1].set_xlim(-0.1,4.2)
ax[1].axvline(s["async_ms"],color="k",ls="--",lw=.8); ax[1].text(s["async_ms"]+0.03,3.45,f"4 streams done: {s['async_ms']:.2f} ms (−{100*(1-s['async_ms']/s['sync_ms']):.0f}%)",fontsize=7.5)
ax[1].set_yticks([3,2,1,0,-1]); ax[1].set_yticklabels(["stream 0","stream 1","stream 2","stream 3","no streams"],fontsize=8); ax[1].set_xlabel("ms from start of one run")
for k,c in col.items(): ax[1].bar(0,0,color=c,label=k)
ax[1].legend(fontsize=7,loc="upper right",ncol=3,bbox_to_anchor=(1,0.86)); ax[1].set_title("Async version: copies of one band overlap kernels of another",fontsize=9); ax[1].set_ylim(-1.6,3.8)
plt.tight_layout(); plt.savefig("report/fig/gpu_results.png",dpi=170)

# thread/block layout diagram
fig,ax=plt.subplots(1,3,figsize=(9.4,3.0))
a=ax[0]; a.set_title("Grid: 4096×4096 image\n(optimized: 128×256 blocks of 32×16 threads)",fontsize=8)
for i in range(9):
    for j in range(9): a.add_patch(Rectangle((i,j),1,1,fill=False,lw=.6,color="#2a6fdb"))
a.add_patch(Rectangle((3,5),1,1,color="#2a6fdb",alpha=.5)); a.add_patch(Rectangle((4.2,4.6),3.4,1.9,color="white",zorder=3)); a.text(4.3,5.5,"1 block = 32×16\noutput pixels",fontsize=7,va="center",zorder=4)
a.text(4.5,-0.6,"blockIdx.x → (x0 = 32·bx)",ha="center",fontsize=7); a.text(-0.4,4.5,"blockIdx.y →",rotation=90,va="center",fontsize=7)
a.set_xlim(-1,9.5); a.set_ylim(-1,9.5); a.invert_yaxis(); a.axis("off")
a=ax[1]; a.set_title("Shared-memory tile per block\n(36×20 bytes = tile + 2-px halo, +1 pad col)",fontsize=8)
a.add_patch(Rectangle((0,0),36,20,color="#f0ad4e",alpha=.35)); a.add_patch(Rectangle((2,2),32,16,color="#2a6fdb",alpha=.45))
a.add_patch(Rectangle((10,6),5,5,fill=False,lw=1.5,color="#d9534f")); a.text(12.5,14.5,"5×5 window of\nthread (10,6)",fontsize=7,ha="center",color="#d9534f")
a.text(18,-1.3,"halo (R=2) loaded once, cooperatively",ha="center",fontsize=7); a.text(18,21.8,"512 threads load 720 B with coalesced row reads,\n__syncthreads(), then 25 reads each from smem",ha="center",fontsize=6.6,va="top")
a.set_xlim(-2,38); a.set_ylim(-3,26); a.invert_yaxis(); a.axis("off")
a=ax[2]; a.set_title("Async: 4 horizontal bands × 4 CUDA streams",fontsize=8)
cs=["#2a6fdb","#5cb85c","#f0ad4e","#9b59b6"]
for k in range(4):
    a.add_patch(Rectangle((0,k*10),20,10,color=cs[k],alpha=.45)); a.text(10,k*10+5,f"band {k}: rows {k*1024}–{k*1024+1023}\nstream {k}: H2D → kernel → D2H",ha="center",va="center",fontsize=6.8)
a.text(10,41.5,"pinned host buffers + cudaMemcpyAsync;\neach band copies its 2-row halo too",ha="center",va="top",fontsize=6.6)
a.set_xlim(-1,21); a.set_ylim(-1,47); a.invert_yaxis(); a.axis("off")
plt.tight_layout(); plt.savefig("report/fig/arch_p3.png",dpi=170)
