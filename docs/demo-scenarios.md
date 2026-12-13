# Сценарии демонстрации

## Успешная проверка
1. Загрузить JPEG/PNG в Image Service.
2. Создать Inspection с полученным imageId.
3. Production последовательно вызывает Image, Vision, Quality.
4. Quality возвращает ACCEPTED или REJECTED по результату демонстрационной CV-эвристики.
5. События публикуются в RabbitMQ.
6. Reporting агрегирует события в отчёт.

## Ошибка
1. Создать Inspection с несуществующим imageId.
2. Production не сможет получить метаданные от Image.
3. Inspection сохранится со статусом FAILED.
4. Публикуется inspection.failed, клиент получает HTTP 503.
5. Повторить можно с корректным imageId и новым Idempotency-Key.

## Идемпотентность
Повторить один и тот же запрос с тем же Idempotency-Key. Сервис возвращает сохранённый результат вместо создания второй операции.
