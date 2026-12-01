CREATE TABLE IF NOT EXISTS interactions (
  event_id   CHAR(36) PRIMARY KEY,          -- clave de idempotencia
  user_hash  VARCHAR(64) NOT NULL,          -- ID anonimizado (sin PII)
  product_id INT NOT NULL,
  type       ENUM('click','purchase','view') NOT NULL,
  ts         DATETIME NOT NULL,
  INDEX idx_user (user_hash), INDEX idx_ts (ts)
);
