import json, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9})
NAVY="#0B3D6B"; BLUE="#1F6FB2"; ORANGE="#E8912D"; GREEN="#3F8F5A"; GRAY="#55657A"

# ---------- diagrama de secuencia
parts=["Tienda React","ALB + Nginx","rec-api","SageMaker\nEndpoint","RabbitMQ","event-consumer","RDS MySQL"]
xs=[i*1.55 for i in range(len(parts))]
fig,ax=plt.subplots(figsize=(10.5,6.3)); ax.set_xlim(-0.9,xs[-1]+0.9); ax.set_ylim(-13.6,1); ax.axis("off")
for x,p in zip(xs,parts):
    ax.add_patch(FancyBboxPatch((x-0.68,0),1.36,0.75,boxstyle="round,pad=0.02",fc=BLUE if "SageMaker" not in p else ORANGE,ec=NAVY))
    ax.text(x,0.37,p,ha="center",va="center",color="white",fontsize=8.5,weight="bold")
    ax.plot([x,x],[0,-14],ls="--",color="#9AA8B8",lw=0.8)
msgs=[(0,1,"GET /v1/recommendations/1234?explain=true  (HTTPS, x-api-key)"),
(1,1,"valida TLS · rate limit 100 req/min · caché 30 s"),
(1,2,"proxy_pass (timeout 2 s, X-Request-Id)"),
(2,2,"valida API Key y parámetros (Pydantic)"),
(2,3,"InvokeEndpoint {user_id, n, history, explain}"),
(3,3,"model_fn/predict_fn: Top-N SVD híbrido + explicación"),
(3,2,"200 JSON {items, score, explanation}","r"),
(2,1,"200 RecommendationResponse (latency_ms)","r"),
(1,0,"200 JSON → bloque «Recomendado para ti»","r"),
(0,1,"POST /v1/interactions {user_hash, product_id, type}"),
(1,2,"proxy_pass"),
(2,4,"basic_publish(exchange=interactions, persistente)"),
(2,0,"202 Accepted {event_id}","r"),
(4,5,"entrega cola interactions.persist"),
(5,6,"INSERT IGNORE (event_id único)"),
(5,4,"ack  (error → nack → DLX interactions.dead)","r")]
y=-1.45
for idx,m in enumerate(msgs):
    if idx==9:
        y-=0.55; ax.text(-0.85,y+0.4,"Flujo 2: registro de interacción (asíncrono)",fontsize=8,weight="bold",color=ORANGE)
    a,b,t=m[0],m[1],m[2]; ret=len(m)>3
    if a==b:
        ax.annotate("",xy=(xs[a]+0.05,y-0.35),xytext=(xs[a]+0.05,y),arrowprops=dict(arrowstyle="->",connectionstyle="bar,fraction=-0.6",color=GRAY,lw=1))
        ax.text(xs[a]+0.42,y-0.17,t,fontsize=7.6,va="center",style="italic",color="#33404F")
        y-=0.8; continue
    ax.annotate("",xy=(xs[b],y),xytext=(xs[a],y),arrowprops=dict(arrowstyle="->",color=GREEN if ret else NAVY,lw=1.2,ls="--" if ret else "-"))
    ax.text((xs[a]+xs[b])/2,y+0.12,t,ha="center",fontsize=7.6,color="#1d2733")
    y-=0.75
ax.text(-0.85,-0.7,"Flujo 1: recomendación (síncrono)",fontsize=8,weight="bold",color=BLUE)
plt.tight_layout(); plt.savefig("docs/img/secuencia.png",dpi=200); plt.close()

# ---------- curva de entrenamiento
v1=json.load(open("artifacts/model_v1/metadata.json")); v2=json.load(open("artifacts/model/metadata.json"))
fig,ax=plt.subplots(1,2,figsize=(10,3.2))
ax[0].plot([h["epoch"] for h in v1["history"]],[h["train_rmse"] for h in v1["history"]],color=GRAY,marker="o",ms=3,label="v1 (EP1: lr .01, reg .05, 20 ép.)")
ax[0].plot([h["epoch"] for h in v2["history"]],[h["train_rmse"] for h in v2["history"]],color=BLUE,marker="o",ms=3,label="v2 (lr .03, reg .08, 30 ép.)")
ax[0].axhline(v1["metrics"]["rmse"],color=GRAY,ls=":",lw=1); ax[0].axhline(v2["metrics"]["rmse"],color=BLUE,ls=":",lw=1)
ax[0].text(21,v2["metrics"]["rmse"]+0.02,f"RMSE test v2 = {v2['metrics']['rmse']:.3f}",color=BLUE,fontsize=7.5)
ax[0].set_title("RMSE: entrenamiento (línea) vs test (punteada)",weight="bold"); ax[0].set_xlabel("Época"); ax[0].legend(fontsize=7.5,frameon=False)
for s in ["top","right"]: ax[0].spines[s].set_visible(False); ax[1].spines[s].set_visible(False)
labels=["Best sellers\n(línea base)","SVD v1","SVD v2\nhíbrido"]
vals=[v2["metrics"]["baseline_best_sellers"]["hitrate@10"],v1["metrics"]["hitrate@10"],v2["metrics"]["hitrate@10"]]
b=ax[1].bar(labels,[v*100 for v in vals],color=[GRAY,"#8FB3D9",BLUE])
for r,v in zip(b,vals): ax[1].text(r.get_x()+r.get_width()/2,v*100+0.2,f"{v*100:.1f}%",ha="center",fontsize=8)
ax[1].set_title("HitRate@10 (2.000 usuarios de test)",weight="bold"); ax[1].set_ylabel("%")
plt.tight_layout(); plt.savefig("docs/img/modelo.png",dpi=200); plt.close()

# ---------- latencias
L=json.load(open("results/load_local.json"))["load"]; L5=json.load(open("results/load_local_backlog5.json"))["load"]
u=[r["usuarios"] for r in L]
fig,ax=plt.subplots(1,2,figsize=(10,3.1))
for k,c in [("p50",GREEN),("p95",ORANGE),("p99",NAVY)]:
    ax[0].plot(u,[r[k] for r in L],marker="o",color=c,label=k)
ax[0].plot(u,[r["p99"] for r in L5],marker="x",ls="--",color="#B03A2E",label="p99 antes (backlog 5)")
ax[0].set_yscale("log"); ax[0].axhline(500,color="#B03A2E",lw=0.8,ls=":"); ax[0].text(1,560,"SLO 500 ms",fontsize=7.5,color="#B03A2E")
ax[0].set_xlabel("Usuarios concurrentes"); ax[0].set_ylabel("ms (log)"); ax[0].set_title("Latencia por concurrencia",weight="bold"); ax[0].legend(fontsize=7.5,frameon=False)
ax[1].bar([str(x) for x in u],[r["rps"] for r in L],color=BLUE); ax[1].set_xlabel("Usuarios concurrentes"); ax[1].set_ylabel("solicitudes/s")
ax[1].set_title("Throughput (0% errores)",weight="bold")
for s in ["top","right"]: ax[0].spines[s].set_visible(False); ax[1].spines[s].set_visible(False)
plt.tight_layout(); plt.savefig("docs/img/carga.png",dpi=200); plt.close()
print("ok")
