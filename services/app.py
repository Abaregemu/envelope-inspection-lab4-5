import os, sqlite3, uuid, json, hashlib, base64, time
from datetime import datetime, timezone
from fastapi import FastAPI, UploadFile, File, Form, Header, HTTPException, Request
from fastapi.responses import JSONResponse
import httpx
import pika

SERVICE=os.getenv("SERVICE","production")
DB=os.getenv("DB_PATH","/tmp/app.db")
RABBIT=os.getenv("RABBIT_URL","amqp://guest:guest@localhost:5672/%2F")
IMAGE_URL=os.getenv("IMAGE_URL","http://localhost:8002")
VISION_URL=os.getenv("VISION_URL","http://localhost:8003")
QUALITY_URL=os.getenv("QUALITY_URL","http://localhost:8004")
app=FastAPI(title=f"{SERVICE}-service", version="1.0.0",
 description="Учебная реализация микросервиса системы контроля конвертов")
os.makedirs(os.path.dirname(DB) or ".",exist_ok=True)

def conn():
    c=sqlite3.connect(DB, timeout=10); c.row_factory=sqlite3.Row; return c
def init():
    with conn() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS records
          (id TEXT PRIMARY KEY, data TEXT NOT NULL, created_at TEXT NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS idem
          (key TEXT PRIMARY KEY, response TEXT NOT NULL)""")
init()

def save(id,data):
    with conn() as c:
        c.execute("INSERT OR REPLACE INTO records VALUES(?,?,?)",
          (id,json.dumps(data),datetime.now(timezone.utc).isoformat()))
def get(id):
    with conn() as c:
        r=c.execute("SELECT data FROM records WHERE id=?",(id,)).fetchone()
        return json.loads(r["data"]) if r else None
def all_records():
    with conn() as c: rows=c.execute("SELECT data FROM records ORDER BY created_at DESC").fetchall()
    return [json.loads(x["data"]) for x in rows]
def event(name,payload,correlation_id=None):
    body={"eventId":str(uuid.uuid4()),"eventType":name,
      "occurredAt":datetime.now(timezone.utc).isoformat(),"schemaVersion":1,
      "correlationId":correlation_id or str(uuid.uuid4()),"payload":payload}
    try:
        p=pika.URLParameters(RABBIT); p.socket_timeout=2
        con=pika.BlockingConnection(p); ch=con.channel()
        ch.exchange_declare(exchange="envelope.events",exchange_type="topic",durable=True)
        ch.basic_publish(exchange="envelope.events",routing_key=name,
          body=json.dumps(body).encode(),properties=pika.BasicProperties(delivery_mode=2))
        con.close()
    except Exception as e:
        print("RabbitMQ publish warning:",str(e),flush=True)
    return body

@app.exception_handler(Exception)
async def errors(request, exc):
    return JSONResponse(status_code=500,content={"type":"about:blank","title":"Internal Server Error",
      "status":500,"detail":str(exc),"instance":str(request.url.path),"correlationId":str(uuid.uuid4())})

@app.get("/health")
def health(): return {"service":SERVICE,"status":"UP"}

if SERVICE=="image":
    @app.post("/api/v1/images",status_code=201)
    async def upload(file:UploadFile=File(...),envelopeId:str=Form(...),
                     idempotency_key:str=Header(...,alias="Idempotency-Key")):
        if len(idempotency_key)<8: raise HTTPException(400,"Idempotency-Key must contain at least 8 characters")
        raw=await file.read()
        if file.content_type not in ("image/jpeg","image/png"):
            raise HTTPException(415,detail={"title":"Unsupported image format","status":415})
        if len(raw)>5*1024*1024: raise HTTPException(413,"Image exceeds 5 MB")
        with conn() as c:
            old=c.execute("SELECT response FROM idem WHERE key=?",(idempotency_key,)).fetchone()
            if old: return json.loads(old["response"])
        image_id="IMG-"+uuid.uuid4().hex[:10]
        # Demo stores binary data as base64 in its own SQLite DB (MinIO is not required).
        data={"imageId":image_id,"envelopeId":envelopeId,"contentType":file.content_type,
          "sizeBytes":len(raw),"checksumSha256":hashlib.sha256(raw).hexdigest(),
          "status":"STORED","fileBase64":base64.b64encode(raw).decode()}
        save(image_id,data)
        public={k:v for k,v in data.items() if k!="fileBase64"}
        with conn() as c: c.execute("INSERT OR REPLACE INTO idem VALUES(?,?)",(idempotency_key,json.dumps(public)))
        event("image.stored",{"imageId":image_id,"envelopeId":envelopeId})
        return public

    @app.get("/api/v1/images/{image_id}")
    def image_metadata(image_id:str):
        x=get(image_id)
        if not x: raise HTTPException(404,"Image not found")
        return {k:v for k,v in x.items() if k!="fileBase64"}
    @app.get("/internal/v1/images/{image_id}/metadata")
    def internal_metadata(image_id:str):
        x=get(image_id)
        if not x: raise HTTPException(404,"Image not found")
        return {k:x[k] for k in ("imageId","checksumSha256","contentType","sizeBytes","envelopeId")}
    @app.get("/internal/v1/images/{image_id}/content")
    def content(image_id:str):
        x=get(image_id)
        if not x: raise HTTPException(404,"Image not found")
        return {"imageId":image_id,"contentType":x["contentType"],"fileBase64":x["fileBase64"]}

elif SERVICE=="vision":
    @app.post("/internal/v1/analyses")
    async def analyze(body:dict):
        image_id=body.get("imageId")
        if not image_id: raise HTTPException(400,"imageId is required")
        async with httpx.AsyncClient(timeout=5) as client:
            r=await client.get(f"{IMAGE_URL}/internal/v1/images/{image_id}/metadata")
            if r.status_code!=200: raise HTTPException(404,"Image not found in image-service")
            meta=r.json()
        # Transparent demo heuristic: deterministic sample result, not a trained CV model.
        seed=int(meta["checksumSha256"][:2],16)
        damaged=(seed%3==0)
        detections=[{"class":"crease","confidence":0.91,"bbox":[120,80,260,190]}] if damaged else []
        analysis_id="AN-"+uuid.uuid4().hex[:10]
        result={"analysisId":analysis_id,"imageId":image_id,"modelVersion":"demo-cv-1.0",
          "status":"COMPLETED","defects":detections,"defectCount":len(detections),
          "processingMs":24,"note":"Учебная имитация CV: результат вычисляется по checksum, не является реальной ML-детекцией."}
        save(analysis_id,result); event("vision.analysis-completed",result)
        return result
    @app.get("/api/v1/analyses/{analysis_id}")
    def analysis(analysis_id:str):
        x=get(analysis_id)
        if not x: raise HTTPException(404,"Analysis not found")
        return x

elif SERVICE=="quality":
    @app.post("/internal/v1/quality-decisions")
    def decide(body:dict):
        if not body.get("analysisId"): raise HTTPException(400,"analysisId is required")
        defects=body.get("defects",[])
        decision="REJECTED" if defects else "ACCEPTED"
        did="QD-"+uuid.uuid4().hex[:10]
        result={"decisionId":did,"inspectionId":body.get("inspectionId"),
          "analysisId":body["analysisId"],"decision":decision,
          "reason":"Обнаружены дефекты" if defects else "Дефекты не обнаружены","defects":defects,
          "ruleVersion":"quality-rules-1.0"}
        save(did,result); event("quality.decision-made",result)
        if decision=="REJECTED": event("quality.envelope-rejected",result)
        return result
    @app.get("/api/v1/quality-decisions/{decision_id}")
    def decision(decision_id:str):
        x=get(decision_id)
        if not x: raise HTTPException(404,"Decision not found")
        return x

elif SERVICE=="production":
    @app.post("/api/v1/inspections",status_code=202)
    async def create_inspection(body:dict, idempotency_key:str=Header(...,alias="Idempotency-Key")):
        if len(idempotency_key)<8: raise HTTPException(400,"Idempotency-Key must contain at least 8 characters")
        required=["envelopeId","lineId","batchId","imageId"]
        if any(not body.get(k) for k in required): raise HTTPException(400,"Required: "+", ".join(required))
        with conn() as c:
            old=c.execute("SELECT response FROM idem WHERE key=?",(idempotency_key,)).fetchone()
            if old: return json.loads(old["response"])
        iid="INSP-"+uuid.uuid4().hex[:10]
        record={"inspectionId":iid,**{k:body[k] for k in required},"status":"PROCESSING"}
        save(iid,record)
        try:
            async with httpx.AsyncClient(timeout=8) as client:
                im=await client.get(f"{IMAGE_URL}/internal/v1/images/{body['imageId']}/metadata")
                if im.status_code!=200: raise RuntimeError("Image service: image not found")
                vr=await client.post(f"{VISION_URL}/internal/v1/analyses",json={"imageId":body["imageId"]})
                vr.raise_for_status(); vision=vr.json()
                qr=await client.post(f"{QUALITY_URL}/internal/v1/quality-decisions",
                  json={"inspectionId":iid,"analysisId":vision["analysisId"],"defects":vision["defects"]})
                qr.raise_for_status(); quality=qr.json()
            record.update({"status":quality["decision"],"analysisId":vision["analysisId"],
              "decisionId":quality["decisionId"],"defects":vision["defects"],"reason":quality["reason"]})
            save(iid,record)
            with conn() as c: c.execute("INSERT OR REPLACE INTO idem VALUES(?,?)",(idempotency_key,json.dumps(record)))
            event("inspection.completed",record)
            return record
        except Exception as e:
            record.update({"status":"FAILED","error":str(e)})
            save(iid,record); event("inspection.failed",record)
            raise HTTPException(503,detail={"title":"Inspection could not be completed","status":503,
              "detail":str(e),"inspectionId":iid})
    @app.get("/api/v1/inspections")
    def inspections(): return {"items":all_records(),"total":len(all_records())}
    @app.get("/api/v1/inspections/{inspection_id}")
    def inspection(inspection_id:str):
        x=get(inspection_id)
        if not x: raise HTTPException(404,"Inspection not found")
        return x

elif SERVICE=="reporting":
    def consume_once():
        try:
            p=pika.URLParameters(RABBIT); p.socket_timeout=2
            con=pika.BlockingConnection(p); ch=con.channel()
            ch.exchange_declare(exchange="envelope.events",exchange_type="topic",durable=True)
            ch.queue_declare(queue="reporting.events",durable=True)
            for key in ["inspection.completed","inspection.failed","quality.decision-made","quality.envelope-rejected"]:
                ch.queue_bind(exchange="envelope.events",queue="reporting.events",routing_key=key)
            method,props,body=ch.basic_get("reporting.events",auto_ack=False)
            if method:
                e=json.loads(body); eid=e["eventId"]
                if not get(eid): save(eid,e)
                ch.basic_ack(method.delivery_tag)
            con.close()
        except Exception as e: print("Reporting consumer waiting:",str(e),flush=True)
    @app.get("/api/v1/reports/quality")
    def quality_report():
        # Pull queued events as a simple demonstrator; queue data is persisted in reporting DB.
        for _ in range(50): consume_once()
        events=all_records()
        decisions=[x["payload"] for x in events if x.get("eventType")=="quality.decision-made"]
        accepted=sum(1 for x in decisions if x.get("decision")=="ACCEPTED")
        rejected=sum(1 for x in decisions if x.get("decision")=="REJECTED")
        total=accepted+rejected
        return {"total":total,"accepted":accepted,"rejected":rejected,
          "rejectionRatePercent":round(rejected*100/total,2) if total else 0,
          "source":"RabbitMQ events; eventual consistency"}
    @app.get("/api/v1/reports/defects")
    def defect_report():
        for _ in range(50): consume_once()
        events=all_records(); counts={}
        for x in events:
            if x.get("eventType")=="quality.decision-made":
                for d in x.get("payload",{}).get("defects",[]): counts[d["class"]]=counts.get(d["class"],0)+1
        return {"defects":counts}
