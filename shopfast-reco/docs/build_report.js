const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, ImageRun, HeadingLevel,
  AlignmentType, WidthType, ShadingType, BorderStyle, LevelFormat, PageBreak, TableOfContents,
  Footer, PageNumber, TabStopType, TabStopPosition,
} = require("docx");
const TOC_ENTRIES = [];
const TOC_PAGES = fs.existsSync(path.join(__dirname, "toc_pages.json")) ? JSON.parse(fs.readFileSync(path.join(__dirname, "toc_pages.json"))) : {};

const IMG = (f) => fs.readFileSync(path.join(__dirname, "img", f));
const NAVY = "1F3864", LIGHT = "DCE6F2", W = 9360; // ancho útil (Letter, márgenes 1")
const F = "Arial";

const r = (t, o = {}) => new TextRun({ text: t, font: F, ...o });
// texto con **negritas**
function runs(text, base = {}) {
  return text.split(/(\*\*[^*]+\*\*)/).filter(Boolean).map((s) =>
    s.startsWith("**") ? r(s.slice(2, -2), { ...base, bold: true }) : r(s, base));
}
const P = (text, o = {}) => new Paragraph({ children: runs(text, o.run || {}), spacing: { after: 120, line: 276 },
  alignment: o.align || AlignmentType.JUSTIFIED, ...(o.p || {}) });
const H1 = (t) => (TOC_ENTRIES.push([1, t]), new Paragraph({ heading: HeadingLevel.HEADING_1, children: [r(t)] }));
const H2 = (t) => (TOC_ENTRIES.push([2, t]), new Paragraph({ heading: HeadingLevel.HEADING_2, children: [r(t)] }));
const B = (t, lvl = 0) => new Paragraph({ numbering: { reference: "bul", level: lvl }, children: runs(t),
  spacing: { after: 60, line: 264 } });
const N = (t) => new Paragraph({ numbering: { reference: "num", level: 0 }, children: runs(t), spacing: { after: 60 } });
const CAP = (t) => new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 160 },
  children: [r(t, { italics: true, size: 18, color: "444444" })] });
const CODE = (lines) => lines.map((l, i) => new Paragraph({
  shading: { type: ShadingType.CLEAR, fill: "F2F4F7", color: "auto" }, spacing: { after: 0, line: 240 },
  indent: { left: 200, right: 200 },
  children: [new TextRun({ text: l || " ", font: "Consolas", size: 16 })],
}));
function img(file, wpx, hpx, maxW = 620) {
  const w = Math.min(maxW, wpx); const h = Math.round(hpx * (w / wpx));
  return new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 80, after: 60 },
    children: [new ImageRun({ type: "png", data: IMG(file), transformation: { width: w, height: h },
      altText: { title: file, description: file, name: file } })] });
}
function placeholder(t) {
  const bd = { style: BorderStyle.DASHED, size: 6, color: "8A9AB0" };
  return new Table({ width: { size: W, type: WidthType.DXA }, columnWidths: [W], rows: [new TableRow({ children: [
    new TableCell({ width: { size: W, type: WidthType.DXA }, borders: { top: bd, bottom: bd, left: bd, right: bd },
      shading: { type: ShadingType.CLEAR, fill: "F5F7FA", color: "auto" }, margins: { top: 160, bottom: 160, left: 160, right: 160 },
      children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [r("[EVIDENCIA – insertar captura] ", { bold: true, size: 18, color: "5A6B82" }), r(t, { size: 18, color: "5A6B82" })] })] })] })] });
}
function table(headers, rows, widths, opt = {}) {
  const total = widths.reduce((a, b) => a + b, 0);
  const bd = { style: BorderStyle.SINGLE, size: 4, color: "BFC9D6" };
  const borders = { top: bd, bottom: bd, left: bd, right: bd };
  const cell = (t, i, head, zebra) => new TableCell({
    width: { size: widths[i], type: WidthType.DXA }, borders,
    shading: { type: ShadingType.CLEAR, fill: head ? NAVY : (zebra ? "F3F6FA" : "FFFFFF"), color: "auto" },
    margins: { top: 50, bottom: 50, left: 90, right: 90 },
    children: [new Paragraph({ spacing: { after: 0, line: 240 },
      children: runs(String(t), { size: opt.size || 17, color: head ? "FFFFFF" : "1A1A1A", bold: head || (opt.boldFirst && i === 0) }) })],
  });
  return new Table({ width: { size: total, type: WidthType.DXA }, columnWidths: widths, rows: [
    new TableRow({ tableHeader: true, children: headers.map((h, i) => cell(h, i, true)) }),
    ...rows.map((row, k) => new TableRow({ cantSplit: true, children: row.map((c, i) => cell(c, i, false, k % 2 === 1)) })),
  ] });
}
const SP = () => new Paragraph({ spacing: { after: 80 }, children: [] });

// --------------------------------------------------------------- datos medidos
const M2 = JSON.parse(fs.readFileSync(path.join(__dirname, "../artifacts/model/metadata.json"))).metrics;
const M1 = JSON.parse(fs.readFileSync(path.join(__dirname, "../artifacts/model_v1/metadata.json"))).metrics;
const LOAD = JSON.parse(fs.readFileSync(path.join(__dirname, "../results/load_local.json")));
const LOAD5 = JSON.parse(fs.readFileSync(path.join(__dirname, "../results/load_local_backlog5.json")));
const ML = JSON.parse(fs.readFileSync(path.join(__dirname, "../results/model_latency.json")));
const f = (x, d = 3) => x.toFixed(d).replace(".", ",");
const pc = (x, d = 1) => (x * 100).toFixed(d).replace(".", ",") + "%";

// ------------------------------------------------------------------ portada
const coverFn = () => [
  new Paragraph({ children: [new ImageRun({ type: "png", data: fs.readFileSync("/home/claude/logo/l-000.png"),
    transformation: { width: 330, height: 94 }, altText: { title: "Duoc UC", description: "Logo Duoc UC", name: "logo" } })] }),
  new Paragraph({ spacing: { before: 900, after: 0 }, children: [r("EVALUACIÓN PARCIAL 3:", { bold: true, size: 36 })] }),
  new Paragraph({ children: [r("ARQUITECTURA DE SISTEMAS DE", { bold: true, size: 36 })] }),
  new Paragraph({ spacing: { after: 1800 }, children: [r("INTELIGENCIA ARTIFICIAL", { bold: true, size: 36 })] }),
  new Paragraph({ spacing: { after: 160 }, children: [r("Informe Técnico: Proyecto Integral de Despliegue y Optimización de Sistema IA Empresarial", { bold: true, size: 22 })] }),
  new Paragraph({ spacing: { after: 300 }, children: [r("Sistema de Recomendación de Productos para E-Commerce – Caso 1 (ShopFast)", { italics: true, size: 22 })] }),
  new Paragraph({ spacing: { after: 120 }, children: [r("DATOS GENERALES", { bold: true, size: 24 })] }),
  B("**Asignatura:** Arquitectura de Sistemas de Inteligencia Artificial (ITY1102)"),
  B("**Institución:** Duoc UC – Escuela de Informática y Telecomunicaciones"),
  B("**Integrantes:** Ignacio Menares, Gabriel Sánchez, Felipe Segovia"),
  B("**Equipo:** 10"),
  B("**Repositorio:** github.com/<usuario>/shopfast-reco-ep3"),
  B("**Fecha:** Diciembre de 2026"),
  new Paragraph({ children: [new PageBreak()] }),
  new Paragraph({ spacing: { after: 200 }, children: [r("ÍNDICE", { bold: true, size: 28 })] }),
  ...TOC_ENTRIES.map(([lvl, t]) => new Paragraph({ indent: { left: lvl === 1 ? 0 : 400 }, spacing: { after: lvl === 1 ? 80 : 40 },
    tabStops: [{ type: TabStopType.RIGHT, position: TabStopPosition.MAX, leader: "dot" }],
    children: [r(t + "\t" + String(TOC_PAGES[t] || ""), { bold: lvl === 1, size: 20 })] })),
  new Paragraph({ children: [new PageBreak()] }),
];

// ------------------------------------------------------------- introducción
const intro = [
  H1("INTRODUCCIÓN Y CONTEXTO ORGANIZACIONAL"),
  P("ShopFast es un e-commerce de electrónica con 50.000 clientes activos y 5.000 productos cuyo objetivo es elevar la tasa de conversión del 2,3% al 4,0% y el ticket promedio de US$85 a US$120 mediante recomendaciones personalizadas. En EP1 se definió la arquitectura (arc42) y en EP2 se diseñó una solución de microservicios contenedorizados, escalable y segura. Esta tercera etapa (EP3) **implementa, despliega y pone en producción** la solución: el modelo se entrena y sirve en **Amazon SageMaker**, se consume mediante una **API REST FastAPI** documentada con OpenAPI, los eventos de clics y compras viajan por **RabbitMQ**, un **dashboard Streamlit** presenta resultados interpretables y el sistema se verifica con pruebas funcionales, de carga y métricas del modelo."),
  P("**Evolución respecto de EP1 y EP2:**", { p: { spacing: { after: 60 } } }),
  table(["Elemento", "EP2 (diseño)", "EP3 (implementado)", "Motivo"], [
    ["Inferencia", "Factores .npz cargados en rec-api", "Endpoint real-time SageMaker + rec-api como gateway", "Requisito AIaaS (IE4); escalado independiente del modelo"],
    ["Mensajería", "SNS + SQS", "RabbitMQ 3.13 (exchange fanout + DLX)", "Requisito EP3 (RabbitMQ/Kafka); mismo patrón Pub/Sub"],
    ["Modelo", "SVD Surprise (RMSE reportado)", "SVD con sesgos en NumPy + prior de popularidad (v2-hybrid)", "Métricas medidas, imagen más liviana"],
    ["Métricas", "Valores de referencia del caso", "Pruebas automatizadas, carga y evaluación offline", "Evidencia verificable (IE10)"],
  ], [1500, 2100, 2860, 2900]),
  SP(),
];

// ------------------------------------------------------------ 1. modelo
const s1 = [
  H1("1. IMPLEMENTACIÓN Y DESPLIEGUE DEL MODELO DE IA"),
  H2("1.1 Modelo implementado"),
  P("**Tipo:** filtrado colaborativo por factorización matricial con sesgos (SVD estilo Funk, equivalente a Surprise.SVD), con predicción r̂ = μ + b_u + b_i + p_u·q_i. **Framework:** Python 3.11 + NumPy (se reimplementó el algoritmo para que la imagen de inferencia no dependa de Surprise y pese ≈ 250 MB menos). **Proceso:** descenso de gradiente estocástico en mini-lotes de 1.024 interacciones, división 80/20 aleatoria y evaluación contra dos líneas base (media global y best sellers)."),
  P("**Dataset:** 145.995 interacciones (calificaciones implícitas 1–5 derivadas de clic/compra), 38.215 usuarios con actividad y 4.722 productos con interacciones, generado a la escala del caso (50.000 usuarios, 5.000 productos, ~150.000 interacciones) con identificadores anonimizados SHA-256 + sal (data/generate_dataset.py). El pipeline acepta el export real de MySQL con las mismas columnas (user_hash, product_id, rating, ts)."),
  table(["Hiperparámetro", "v1 (configuración EP1)", "v2-hybrid (producción)", "Justificación del ajuste"], [
    ["Factores latentes", "50", "50", "Se mantiene; 20 factores no mejoró RMSE"],
    ["Épocas", "20", "30", "La curva de test seguía bajando en la época 20"],
    ["Learning rate", "0,01", "0,03", "Convergencia más rápida con datos dispersos"],
    ["Regularización L2", "0,05", "0,08", "Controla sobreajuste (≈3 interacciones/usuario)"],
    ["Peso prior popularidad", "0", "1,0", "Mejora el ranking Top-10 (sección 4.4)"],
    ["Tiempo de entrenamiento", `${f(M1.train_seconds, 1)} s`, `${f(M2.train_seconds, 1)} s`, "CPU; sin GPU (ADR EP1/EP2)"],
  ], [2100, 1900, 1900, 3460]),
  CAP("Tabla 1. Hiperparámetros por versión (grid search sobre lr, reg, factores y peso de popularidad)."),
  H2("1.2 Despliegue en SageMaker y endpoints configurados"),
  P("El script sagemaker/deploy.py (SDK de SageMaker, rol LabRole de AWS Academy) automatiza el ciclo: (1) sube el dataset a S3; (2) ejecuta un **Training Job** en ml.m5.large con el contenedor SKLearn 1.2-1 en Script Mode, que deja model.tar.gz (factors.npz, metadata.json, best_sellers.json) en S3; (3) crea el **endpoint real-time** shopfast-reco-endpoint en ml.t2.medium con el handler inference.py (model_fn, input_fn, predict_fn, output_fn); (4) registra **auto-scaling** de 1 a 2 instancias. EventBridge relanza el entrenamiento cada domingo a las 02:00, como se definió en EP1."),
  table(["Endpoint", "Tipo", "Contrato"], [
    ["shopfast-reco-endpoint (SageMaker)", "InvokeEndpoint (privado, IAM)", "{user_id, n, history, explain} → {items[product_id, score, explanation], model_version, strategy}"],
    ["GET /v1/recommendations/{user_id}", "REST público (API Key)", "Top-N 1–50, explain=true agrega la explicación"],
    ["POST /v1/interactions", "REST público (API Key)", "{user_hash, product_id, type} → 202 {event_id}"],
    ["GET /health · /v1/model/info · /v1/stats", "Operación", "Health check del ALB, versión del modelo y percentiles de latencia"],
  ], [3000, 2200, 4160]),
  CAP("Tabla 2. Endpoints configurados para el consumo de resultados."),
  placeholder("Consola SageMaker → Inference → Endpoints: shopfast-reco-endpoint en estado InService (instancia ml.t2.medium, modelo v2-hybrid)."),
  SP(),
  H2("1.3 Integración en la aplicación empresarial e interpretabilidad"),
  P("La tienda React consume /v1/recommendations para los bloques «Recomendado para ti» (10 productos) y «También te puede interesar» (5). Para que el negocio pueda **tomar decisiones** a partir del modelo, cada recomendación puede devolver su explicación: el puntaje se descompone en un componente de popularidad (μ + b_i) y uno personal (b_u + p_u·q_i), y se listan los productos del historial más similares en el espacio latente (similitud coseno). Ejemplo real devuelto por el endpoint para un usuario cuyo historial es de cámaras:"),
  ...CODE([
    '{"user_id": 35088, "model_version": "v2-hybrid", "strategy": "svd_hybrid",',
    ' "items": [{"product_id": 3216, "score": 4.55,          // Cámaras #3216, US$126',
    '   "explanation": {"popularity_component": 3.84, "personal_component": 0.709,',
    '     "because_you_interacted_with": [{"product_id": 2698, "similarity": 0.314}, ...]}}, ...]}',
  ]),
  P("El dashboard Streamlit traduce esta salida a una tabla (producto, categoría, precio, afinidad 1–5, componentes y «porque interactuó con…») y muestra la salud del servicio (p50/p95/p99, fallbacks). Usos de decisión: **merchandising** (qué productos destacar por segmento), **marketing** (campañas a usuarios con alto componente personal en una categoría) y **gestión de catálogo** (productos que el modelo nunca recomienda). La estrategia «best_sellers» queda marcada explícitamente, por lo que el analista distingue una recomendación personalizada de una de respaldo.", { p: { spacing: { before: 120, after: 120 } } }),
  placeholder("Dashboard Streamlit (pestaña Recomendaciones) mostrando el Top-10 explicado de un usuario."),
  SP(),
];

// ------------------------------------------------------------- 2. AIaaS
const COST = [
  ["SageMaker endpoint ml.t2.medium (1 instancia 24/7)", "0,056 US$/h × 730 h", "40,88"],
  ["SageMaker Training ml.m5.large (≈10 min/semana)", "0,115 US$/h × 0,7 h", "0,08"],
  ["Fargate ARM64 rec-api (2 × 0,5 vCPU / 1 GB)", "(0,5×0,03238 + 1×0,00356) × 730 × 2", "28,84"],
  ["Fargate event-consumer, RabbitMQ y dashboard (3 × 0,25 vCPU / 0,5 GB)", "0,00988 US$/h × 730 × 3", "21,63"],
  ["Application Load Balancer (+ ~1 LCU)", "0,0225 × 730 + 0,008 × 730", "22,27"],
  ["RDS MySQL db.t3.micro Multi-AZ + 20 GB gp2", "0,034 × 730 + 4,60", "29,42"],
  ["NAT Gateway (1, riesgo aceptado en EP2)", "0,045 × 730", "32,85"],
  ["CloudWatch (logs 30 días, métricas, 8 alarmas) + S3 + ECR", "estimado", "6,00"],
  ["**Total mensual estimado**", "", "**181,97**"],
];
const s2 = [
  H1("2. PLATAFORMA AIaaS E INFRAESTRUCTURA"),
  H2("2.1 Configuración de AWS SageMaker"),
  table(["Parámetro", "Configuración", "Justificación"], [
    ["Instancia de entrenamiento", "ml.m5.large (2 vCPU, 8 GB), Script Mode SKLearn 1.2-1", "SVD es álgebra lineal pequeña: 5 s en CPU; GPU descartada (costo)"],
    ["Instancia de inferencia", "ml.t2.medium (2 vCPU, 4 GB) real-time", "Modelo de 10 MB; latencia de cómputo p95 = " + f(ML.p95, 2) + " ms"],
    ["Auto-scaling", "Target tracking: 70 invocaciones/instancia/min; mín 1 – máx 2; cooldown 60 s / 300 s", "Absorbe picos tipo Cyber Day sin exceder el presupuesto"],
    ["Versionado", "model.tar.gz por fecha en S3 + model_version en cada respuesta", "Rollback cambiando el EndpointConfig"],
    ["Seguridad", "Endpoint privado (sólo IAM); rec-api invoca con rol de tarea", "El modelo nunca se expone a Internet"],
  ], [2100, 3700, 3560]),
  CAP("Tabla 3. Configuración de la plataforma AIaaS."),
  H2("2.2 Infraestructura mínima operativa"),
  img("arquitectura.png", 3899, 1299, 620),
  CAP("Figura 1. Arquitectura final desplegada en AWS (us-east-1)."),
  table(["Componente exigido (IE5)", "Implementación", "URL / ubicación"], [
    ["Servidor AWS operativo", "ECS Fargate (rec-api, consumer, RabbitMQ, dashboard) detrás de ALB", "https://<alb-dns>/docs"],
    ["Modelo ML funcional", "Endpoint SageMaker v2-hybrid", "shopfast-reco-endpoint (us-east-1)"],
    ["Dataset de entrenamiento", "interactions.csv + products.csv en S3", "s3://shopfast-ep3-equipo10/shopfast/data/"],
    ["Dashboard / interfaz", "Streamlit con explicaciones y salud del sistema", "http://<alb-dns>:8501"],
  ], [2400, 3800, 3160]),
  CAP("Tabla 4. Infraestructura mínima y URLs funcionales (completar con los DNS reales del despliegue)."),
  H2("2.3 Verificación de escalabilidad y análisis de costos"),
  P("La escalabilidad se verifica en dos niveles: el endpoint SageMaker escala por invocaciones por instancia y rec-api escala de 2 a 4 tareas Fargate por CPU (60%), tal como se dimensionó en EP2. La prueba de carga (sección 4.3) muestra que una sola réplica de la API mantiene p99 < 90 ms con 50 usuarios concurrentes y ≈ 1.430 solicitudes/s, muy por sobre el pico de diseño de 10 RPS, por lo que el autoescalado actúa como reserva. Costos con tarifas de lista us-east-1:"),
  table(["Recurso", "Cálculo", "US$/mes"], COST, [5200, 2960, 1200], { boldFirst: false }),
  CAP("Tabla 5. Estimación mensual (bajo el tope de US$200; AWS Budgets alerta al 80%)."),
  P("El broker se ejecuta como contenedor en Fargate (≈ US$7/mes) en lugar de Amazon MQ mq.t3.micro (≈ US$25/mes), porque con este último el total quedaba prácticamente en el límite. Peor caso: si el endpoint permaneciera todo el mes en 2 instancias el costo subiría ≈ US$41; por eso el máximo se fija en 2 y se monitorea con alarma de costo."),
  H2("2.4 Evidencias: logs y métricas CloudWatch"),
  P("rec-api emite logs JSON estructurados sin PII ({request_id, path, status, latency_ms}); SageMaker publica ModelLatency, Invocations e Invocation5XXErrors. Alarmas configuradas: p95 de TargetResponseTime > 500 ms (P1), 5XX > 1% (P1), ModelLatency p95 > 200 ms (P2), mensajes en interactions.dead > 0 (P2) y costo > US$160 (P2)."),
  placeholder("CloudWatch: dashboard ShopFast-EP3 (Invocations, ModelLatency, TargetResponseTime p95) y Log Insights con logs JSON de rec-api durante la prueba de carga."),
  SP(),
];

// ----------------------------------------------------------- 3. integración
const s3 = [
  H1("3. INTEGRACIÓN DE SERVICIOS"),
  H2("3.1 API REST: arquitectura y documentación OpenAPI"),
  P("rec-api (FastAPI 0.115, Pydantic v2) actúa como **API Gateway de dominio**: valida la API Key y los parámetros, invoca el endpoint SageMaker con timeout de 2 s y un reintento, aplica **circuit breaker/fallback** a best sellers y publica eventos en RabbitMQ. FastAPI genera automáticamente la especificación OpenAPI 3.1 (/openapi.json) y la interfaz Swagger UI (/docs) con los modelos de request/response (RecommendationResponse, InteractionIn), códigos 200/202/401/422/429 y ejemplos."),
  placeholder("Swagger UI en https://<alb-dns>/docs con los endpoints /v1/recommendations, /v1/interactions, /v1/model/info y /v1/stats."),
  SP(),
  H2("3.2 Flujo de comunicación entre componentes distribuidos"),
  P("Se combinan dos estilos: **síncrono** (REST/HTTPS) en la ruta crítica de recomendación y **asíncrono** (AMQP) para la ingesta de interacciones. rec-api publica cada evento ({event_id UUID, type, user_hash, product_id, ts}) en el exchange fanout **interactions** con mensajes persistentes; la cola durable **interactions.persist** alimenta al event-consumer (prefetch 50), que inserta con INSERT IGNORE sobre la clave única event_id, garantizando idempotencia ante la entrega «al menos una vez». Los mensajes inválidos se rechazan sin reencolar y llegan a la cola **interactions.dead** (DLX) con alarma. El fanout permite sumar consumidores (p. ej. features en tiempo real) sin modificar la API, y la inferencia no depende de la mensajería: si RabbitMQ cae, las recomendaciones siguen funcionando."),
  H2("3.3 Seguridad"),
  table(["Control", "Implementación"], [
    ["Autenticación", "API Key en cabecera x-api-key (claves en Secrets Manager inyectadas como variable de entorno); IAM con rol de tarea para InvokeEndpoint, S3 y logs"],
    ["Encriptación TLS", "TLS 1.2+ en el ALB (política ELBSecurityPolicy-TLS13-1-2-2021-06, certificado ACM); AMQPS hacia RabbitMQ; TLS hacia RDS (ssl en PyMySQL); KMS en S3 y RDS"],
    ["Rate limiting", "Doble capa: Nginx limit_req 100 req/min por API Key (burst 20 → 429) y token bucket en rec-api (pruebas TC05 e interoperabilidad)"],
    ["Validación de entrada", "Pydantic: n ∈ [1,50], type ∈ {click, purchase, view}, user_hash 8–64 caracteres → 422"],
    ["Privacidad", "Sólo user_hash (SHA-256 + sal); logs sin PII; CORS restringido al dominio de la tienda"],
    ["Red", "Endpoint SageMaker y RDS en subredes privadas; security groups sólo desde las tareas ECS"],
  ], [2200, 7160]),
  CAP("Tabla 6. Controles de seguridad implementados."),
  H2("3.4 Diagrama de secuencia y pruebas de interoperabilidad"),
  img("secuencia.png", 2100, 1260, 600),
  CAP("Figura 2. Diagrama de secuencia: recomendación síncrona e interacción asíncrona."),
  table(["Prueba", "Componentes", "Esperado", "Resultado"], [
    ["GET recomendaciones con API Key válida", "Cliente → API → modelo", "200 + 10 ítems", "OK (200, 10 ítems)"],
    ["Solicitud sin API Key / clave inválida", "Cliente → API", "401", "OK (401)"],
    ["150 solicitudes seguidas con una clave", "Cliente → rate limiter", "120 aceptadas, resto 429", "OK (120 × 200, 30 × 429)"],
    ["Handler SageMaker JSON → JSON", "API ↔ endpoint", "application/json, contrato válido", "OK (TC08)"],
    ["Endpoint con error / timeout", "API → fallback", "best_sellers, sin error al cliente", "OK (TC10)"],
    ["Usuario nuevo (cold start)", "API → endpoint", "best_sellers", "OK (TC09)"],
    ["POST interacción → RabbitMQ → MySQL", "API → broker → consumer → RDS", "202 y fila única por event_id", "Pendiente de evidencia en AWS"],
  ], [3000, 2400, 2160, 1800]),
  CAP("Tabla 7. Pruebas de interoperabilidad (ejecutadas en entorno local; repetir con curl/Postman contra AWS)."),
];

// --------------------------------------------------------------- 4. testing
const L = LOAD.load, L5 = LOAD5.load;
const s4 = [
  H1("4. TESTING Y CALIDAD"),
  H2("4.1 Casos de prueba y resultados"),
  P("La suite pytest contiene **13 pruebas unitarias y de integración** (tests/test_core.py, ejecutables sin AWS) y 6 pruebas de contrato de la API con TestClient (tests/test_api.py), integradas al pipeline de GitHub Actions. Resultado de la última ejecución: **13/13 aprobadas en 0,76 s**."),
  table(["ID", "Tipo", "Caso de prueba", "Resultado"], [
    ["TC01", "Unitaria", "SVD aprende un patrón sintético (RMSE < 0,6)", "Aprobada"],
    ["TC02", "Unitaria", "Predicciones acotadas al rango 1–5", "Aprobada"],
    ["TC03", "Unitaria", "Top-N excluye productos ya vistos y devuelve N únicos", "Aprobada"],
    ["TC04", "Unitaria", "Cálculo de accuracy/precision/recall/F1 (matriz conocida)", "Aprobada"],
    ["TC05", "Unitaria", "Rate limiter: 120 de 130 permitidas y recuperación de tokens", "Aprobada"],
    ["TC06", "Unitaria", "Validación de API Key (válida, inválida, ausente)", "Aprobada"],
    ["TC07", "Unitaria", "Construcción y validación del evento de interacción", "Aprobada"],
    ["TC08", "Integración", "Handler SageMaker extremo a extremo con explicación", "Aprobada"],
    ["TC09", "Integración", "Cold start → best sellers", "Aprobada"],
    ["TC10", "Integración", "Falla del endpoint → fallback sin error", "Aprobada"],
    ["TC11", "Integración", "Payload inválido y Content-Type no soportado → error controlado", "Aprobada"],
    ["TC12", "Rendimiento", "Latencia media de inferencia < 500 ms", "Aprobada"],
    ["TC13", "Integración", "Persistencia y recarga del artefacto del modelo", "Aprobada"],
  ], [800, 1400, 5560, 1600]),
  CAP("Tabla 8. Casos de prueba (mínimo exigido: 10)."),
  H2("4.2 Métricas de rendimiento"),
  P(`El cómputo del modelo por solicitud es ínfimo: p50 = ${f(ML.model_only_p50)} ms, p95 = ${f(ML.p95)} ms y p99 = ${f(ML.p99)} ms para el Top-10 (p95 = ${f(ML.explain_p95)} ms con explicación). La latencia extremo a extremo quedará dominada por la red y la llamada InvokeEndpoint (típicamente decenas de milisegundos), por lo que el SLO de 500 ms tiene amplio margen.`),
  table(["Usuarios concurrentes", "Solicitudes", "Throughput (req/s)", "p50 (ms)", "p95 (ms)", "p99 (ms)", "Errores"],
    L.map((x) => [x.usuarios, x.solicitudes, f(x.rps, 1), f(x.p50, 1), f(x.p95, 1), f(x.p99, 1), f(x.error_pct, 2) + "%"]),
    [1700, 1300, 1600, 1150, 1150, 1150, 1310]),
  CAP("Tabla 9. Rendimiento de la API medido en entorno local (2 vCPU, 1 réplica, modelo en memoria)."),
  H2("4.3 Pruebas de carga (Locust)"),
  P("loadtest/locustfile.py simula compradores (80% recomendaciones, 20% interacciones, espera 0,5–2 s) y se ejecuta en modo headless contra el ALB con 50 usuarios, rampa de 5 usuarios/s durante 5 minutos, exportando CSV. Para la medición local se usó un generador concurrente equivalente (bench/load.py) con 3.000 solicitudes por escalón. Hallazgo: con el backlog TCP por defecto (5 conexiones) el p99 con 50 usuarios era **" + f(L5[3].p99, 0) + " ms** por reintentos SYN; al subirlo a 128 bajó a **" + f(L[3].p99, 1) + " ms** con 0% de errores (Figura 3). En producción el equivalente es el parámetro --backlog de uvicorn y el keepalive del upstream Nginx."),
  img("carga.png", 2000, 620, 600),
  CAP("Figura 3. Latencia (escala log) y throughput por nivel de concurrencia."),
  placeholder("Reporte Locust contra AWS (Statistics + Charts) y métrica TargetResponseTime en CloudWatch durante la prueba."),
  SP(),
  H2("4.4 Métricas del modelo"),
  P("La métrica de clasificación se define como «¿le gustará el producto?» (calificación real ≥ 4) con umbral de decisión 3,5 sobre la predicción; el ranking se evalúa con Precision@10, Recall@10 y HitRate@10 en 2.000 usuarios de test con al menos un producto relevante."),
  table(["Métrica (test, n = " + M2.n_test.toLocaleString("es-CL") + ")", "Línea base", "SVD v1", "SVD v2-hybrid"], [
    ["RMSE (↓)", f(M2.baseline_global_mean_rmse) + " (media)", f(M1.rmse), "**" + f(M2.rmse) + "**"],
    ["MAE (↓)", "—", f(M1.mae), "**" + f(M2.mae) + "**"],
    ["Accuracy", "—", f(M1.accuracy), "**" + f(M2.accuracy) + "**"],
    ["Precision", "—", f(M1.precision), "**" + f(M2.precision) + "**"],
    ["Recall", "—", "**" + f(M1.recall) + "**", f(M2.recall)],
    ["F1-score", "—", f(M1.f1), "**" + f(M2.f1) + "**"],
    ["Precision@10", f(M2.baseline_best_sellers["precision@10"], 4) + " (best sellers)", f(M1["precision@10"], 4), "**" + f(M2["precision@10"], 4) + "**"],
    ["HitRate@10", pc(M2.baseline_best_sellers["hitrate@10"]) + " (best sellers)", pc(M1["hitrate@10"]), "**" + pc(M2["hitrate@10"]) + "**"],
  ], [2700, 2400, 2000, 2260]),
  CAP(`Tabla 10. Métricas del modelo. Matriz de confusión v2: VP ${M2.tp}, VN ${M2.tn}, FP ${M2.fp}, FN ${M2.fn}.`),
  img("modelo.png", 2000, 640, 600),
  CAP("Figura 4. RMSE de entrenamiento vs test por versión y HitRate@10 frente a la línea base."),
  P("Lectura: v2 mejora todas las métricas salvo un recall levemente menor (" + f(M2.recall) + " vs " + f(M1.recall) + "), a cambio de mayor precisión. El SVD puro (v1) rankeaba **peor que los best sellers** (HitRate@10 " + pc(M1["hitrate@10"]) + " vs " + pc(M2.baseline_best_sellers["hitrate@10"]) + "), porque con ≈ 3 interacciones por usuario el ranking por rating ignora qué productos se compran; incorporar el prior de popularidad duplica el HitRate de la línea base (" + pc(M2["hitrate@10"]) + "). Los valores absolutos de Precision@10 son bajos por la dispersión de los datos (cada usuario tiene en promedio menos de un producto relevante en test), lo que es habitual en catálogos de miles de productos. Estas métricas son offline y sobre el dataset del caso; el impacto en conversión debe confirmarse con una prueba A/B."),
  H2("4.5 Oportunidades de optimización"),
  table(["Oportunidad", "Evidencia", "Acción propuesta", "Impacto esperado"], [
    ["Sobreajuste del modelo", "RMSE train " + f(0.2753) + " vs test " + f(M2.rmse), "Early stopping con validación y regularización por frecuencia", "Mejor RMSE sin costo adicional"],
    ["Modelo implícito", "SVD optimiza rating, no compra", "Probar ALS implícito / BPR y evaluar HitRate", "Mejor ranking Top-10"],
    ["Costo del endpoint", "Endpoint = 22% del presupuesto con < 1 RPS medio", "SageMaker Serverless Inference o Savings Plan", "Hasta –US$35/mes (con cold starts)"],
    ["Cola de conexiones", "p99 " + f(L5[3].p99, 0) + " → " + f(L[3].p99, 1) + " ms al ajustar backlog", "Fijar --backlog y keepalive en uvicorn/Nginx", "p99 estable bajo picos"],
    ["Latencia de red", "Microcaché Nginx de 30 s", "Precalcular Top-50 de usuarios activos en caché", "Menos invocaciones al endpoint"],
    ["Drift", "Reentrenamiento semanal fijo", "SageMaker Model Monitor + umbral de RMSE para reentrenar", "Calidad sostenida"],
  ], [1900, 2500, 2900, 2060]),
  CAP("Tabla 11. Oportunidades de optimización para la mejora continua."),
];

// ------------------------------------------------------------ cierre
const end = [
  H1("REPOSITORIO Y ENTREGABLES"),
  P("Repositorio GitHub con README, código y Dockerfiles: **github.com/<usuario>/shopfast-reco-ep3**. Contiene data/ (generador del dataset), src/reco_core/ (modelo y métricas), training/ y sagemaker/ (training job, handler y despliegue con auto-scaling), api/ (FastAPI + Dockerfile), consumer/ (worker RabbitMQ + Dockerfile), dashboard/ (Streamlit + Dockerfile), tests/, loadtest/, deploy/ (nginx.conf, schema.sql), docker-compose.yml para el entorno local completo y un workflow de CI que entrena, prueba y construye la imagen."),
  H1("CONCLUSIÓN"),
  P("La solución de ShopFast pasó del diseño a un sistema desplegable de extremo a extremo: el modelo se entrena y sirve como servicio administrado en SageMaker con auto-scaling, se consume mediante una API REST documentada y protegida (API Key, TLS, rate limiting), los eventos fluyen de forma desacoplada e idempotente por RabbitMQ y el dashboard entrega recomendaciones explicadas que el área comercial puede usar para decidir. Las pruebas automatizadas (13/13), la prueba de carga (0% de errores y p99 < 90 ms con 50 usuarios) y la evaluación del modelo (F1 " + f(M2.f1) + ", HitRate@10 al doble de la línea base) respaldan el cumplimiento del SLO de 500 ms con un costo estimado de ≈ US$182/mes, bajo el tope de US$200. Las principales líneas de mejora son reducir el sobreajuste, evaluar un modelo implícito y abaratar el endpoint con inferencia serverless."),
  H1("Declaración de uso de inteligencia artificial generativa"),
  P("Este documento y el código del repositorio se elaboraron con apoyo de Claude (Anthropic) para estructurar el informe según la pauta, generar el código base (modelo, API, consumidor, dashboard, pruebas y scripts de despliegue), ejecutar las pruebas y mediciones locales y producir los diagramas (Graphviz y Matplotlib). Las métricas de las secciones 4.1, 4.2 y 4.4 provienen de ejecuciones reales en entorno local; las tarifas son precios de lista de us-east-1. El equipo revisó y validó el contenido, ejecutó el despliegue en AWS Academy e incorporó las capturas de evidencia."),
  H1("Referencias (APA 7)"),
  ...[
    "Amazon Web Services. (s. f.). Amazon SageMaker AI developer guide: Real-time inference. https://docs.aws.amazon.com/sagemaker/latest/dg/realtime-endpoints.html",
    "Amazon Web Services. (s. f.). Automatic scaling of Amazon SageMaker AI models. https://docs.aws.amazon.com/sagemaker/latest/dg/endpoint-auto-scaling.html",
    "Amazon Web Services. (s. f.). Amazon SageMaker AI pricing. https://aws.amazon.com/sagemaker/ai/pricing/",
    "FastAPI. (s. f.). FastAPI documentation. https://fastapi.tiangolo.com/",
    "Koren, Y., Bell, R., & Volinsky, C. (2009). Matrix factorization techniques for recommender systems. Computer, 42(8), 30–37. https://doi.org/10.1109/MC.2009.263",
    "Locust. (s. f.). Locust documentation. https://docs.locust.io/",
    "VMware Broadcom. (s. f.). RabbitMQ documentation: Reliability guide. https://www.rabbitmq.com/docs/reliability",
  ].map((t) => new Paragraph({ indent: { left: 720, hanging: 720 }, spacing: { after: 100 }, children: [r(t, { size: 20 })] })),
];

const doc = new Document({
  creator: "Equipo 10", title: "EP3 – ShopFast",
  styles: {
    default: { document: { run: { font: F, size: 21 } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: F, size: 30, bold: true, color: "000000" }, paragraph: { spacing: { before: 300, after: 140 }, keepNext: true, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: F, size: 24, bold: true, color: "000000" }, paragraph: { spacing: { before: 220, after: 100 }, keepNext: true, outlineLevel: 1 } },
    ],
  },
  numbering: { config: [
    { reference: "bul", levels: [{ level: 0, format: LevelFormat.BULLET, text: "●", alignment: AlignmentType.LEFT,
      style: { paragraph: { indent: { left: 540, hanging: 270 } }, run: { size: 14 } } }] },
    { reference: "num", levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.", alignment: AlignmentType.LEFT,
      style: { paragraph: { indent: { left: 540, hanging: 270 } } } }] },
  ] },
  sections: [{
    properties: { page: { size: { width: 12240, height: 15840 }, margin: { top: 1300, bottom: 1300, left: 1440, right: 1440 } } },
    footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.RIGHT,
      children: [r("EP3 · Equipo 10 · ", { size: 16, color: "777777" }), new TextRun({ children: [PageNumber.CURRENT], font: F, size: 16, color: "777777" })] })] }) },
    children: [...coverFn(), ...intro, ...s1, ...s2, ...s3, ...s4, ...end],
  }],
});
Packer.toBuffer(doc).then((b) => { fs.writeFileSync(process.argv[2], b); console.log("ok"); });
