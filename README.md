# Лабораторные работы №4 и №5
## Система обнаружения повреждений конвертов на производственной линии

Проект содержит пять микросервисов: Production, Image, Vision, Quality и Reporting. Взаимодействие выполняется через REST API и события RabbitMQ. Nginx используется как API Gateway.

> **Ограничение демонстрации ЛР4:** Vision Service использует детерминированную учебную имитацию CV-результата на основе контрольной суммы изображения, а не обученную нейросеть. Image Service хранит файл в своей SQLite БД в формате Base64.

## Запуск локально

Требуются Docker Desktop и Docker Compose.

```bash
docker compose up --build -d
docker compose ps
```

Веб-панель: http://localhost:8080

Swagger:
- Production: http://localhost:8001/docs
- Image: http://localhost:8002/docs
- Vision: http://localhost:8003/docs
- Quality: http://localhost:8004/docs
- Reporting: http://localhost:8005/docs

RabbitMQ Management: http://localhost:15672 (учебные учётные данные `guest` / `guest`).

Остановка:

```bash
docker compose down
```

Данные в volumes сохраняются. Полный сброс данных:

```bash
docker compose down -v
```

## Лабораторная работа №4 — микросервисная система

- **Production Service** — создаёт задания на проверку и координирует вызовы Image, Vision и Quality.
- **Image Service** — принимает фотографии, сохраняет их и выдаёт `imageId`.
- **Vision Service** — получает метаданные изображения и формирует демонстрационный результат анализа.
- **Quality Service** — принимает решение `ACCEPTED` или `REJECTED`.
- **Reporting Service** — получает события RabbitMQ и формирует статистику.
- **API Gateway** — единая внешняя точка входа на Nginx.
- **RabbitMQ** — асинхронный обмен событиями.
- **SQLite + Docker Volumes** — отдельное хранилище каждого сервиса.

## Лабораторная работа №5 — CI/CD

[![CI-CD](https://github.com/OWNER/REPOSITORY/actions/workflows/ci-cd.yml/badge.svg)](https://github.com/OWNER/REPOSITORY/actions/workflows/ci-cd.yml)

Замените `OWNER/REPOSITORY` в ссылке выше на владельца и имя своего GitHub-репозитория.

GitHub Actions автоматически запускается при Push в `main`, Pull Request в `main` и вручную. Workflow находится в `.github/workflows/ci-cd.yml`.

Этапы:
1. **Test** — установка зависимостей, проверка синтаксиса Python и запуск pytest для пяти сервисов.
2. **Build images** — сборка пяти Docker-образов.
3. **Publish images** — при Push в `main` публикация пяти образов в GitHub Container Registry (GHCR).

Для публикации используется встроенный `GITHUB_TOKEN` с правом `packages: write`. Секреты не хранятся в исходном коде.

Подробности: [docs/cicd.md](docs/cicd.md).

### Проверка CI/CD

1. Отправьте изменения в `main`.
2. Откройте вкладку **Actions** в GitHub.
3. Убедитесь, что jobs `test`, `build-images` и `publish-images` завершились успешно.
4. Проверьте раздел Packages — там должны появиться образы `envelope-production`, `envelope-image`, `envelope-vision`, `envelope-quality`, `envelope-reporting`.

При Pull Request выполняются тесты и сборка образов; публикация выполняется только при Push в `main`.

### Локальный запуск тестов

```bash
pip install -r services/requirements.txt
pytest -v services/tests
```

## Структура проекта

```text
.
├── .github/workflows/ci-cd.yml
├── gateway/
│   ├── index.html
│   └── nginx.conf
├── services/
│   ├── app.py
│   ├── Dockerfile
│   ├── requirements.txt
│   └── tests/test_services.py
├── docs/
│   ├── architecture.md
│   ├── demo-scenarios.md
│   └── cicd.md
├── docker-compose.yml
└── README.md
```
