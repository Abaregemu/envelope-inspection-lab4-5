# Архитектура реализации

```mermaid
flowchart TD
  Client[Оператор / клиент] --> GW[Nginx API Gateway :8080]
  GW --> P[Production :8000]
  GW --> I[Image :8000]
  GW --> V[Vision :8000]
  GW --> Q[Quality :8000]
  GW --> R[Reporting :8000]
  P -->|REST 1: metadata| I
  P -->|REST 2: analyze| V
  P -->|REST 3: decision| Q
  I -->|image.stored| MQ[(RabbitMQ)]
  V -->|analysis-completed| MQ
  Q -->|decision-made / rejected| MQ
  P -->|inspection.completed / failed| MQ
  MQ --> R
```

У каждого сервиса отдельный SQLite файл в отдельном Docker volume. RabbitMQ передаёт события, а Reporting строит read model и допускает eventual consistency.
