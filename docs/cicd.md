# Лабораторная работа №5 — CI/CD

## Выбранная платформа

Для автоматизации используется GitHub Actions. Платформа интегрирована с GitHub-репозиторием, запускает workflow при Push в `main`, Pull Request в `main` и вручную через `workflow_dispatch`.

## Структура пайплайна

Workflow находится в `.github/workflows/ci-cd.yml` и состоит из трёх jobs:

1. **test** — устанавливает Python 3.12 и зависимости, проверяет синтаксис Python через `compileall`, запускает unit-тесты пяти микросервисов через pytest.
2. **build-images** — после успешных тестов собирает Docker-образы для Production, Image, Vision, Quality и Reporting.
3. **publish-images** — только при Push в `main` после успешных тестов и сборки публикует образы в GitHub Container Registry (GHCR).

Для ускорения установки Python-зависимостей используется кэш pip. Для Docker Buildx при публикации включён кэш слоёв GitHub Actions.

## Публикуемые образы

Образы публикуются в `ghcr.io` с тегами `latest` и SHA коммита:

- `ghcr.io/OWNER/envelope-production`
- `ghcr.io/OWNER/envelope-image`
- `ghcr.io/OWNER/envelope-vision`
- `ghcr.io/OWNER/envelope-quality`
- `ghcr.io/OWNER/envelope-reporting`

Вместо `OWNER` используется имя владельца GitHub-репозитория.

## Секреты и права доступа

Workflow использует встроенный `GITHUB_TOKEN`, который предоставляет GitHub Actions. Токен не записывается в исходный код. Для job публикации явно задаётся разрешение `packages: write`; для остальных jobs достаточно `contents: read`.

Дополнительные пароли и токены в репозитории не хранятся.

## Как проверить

1. Отправить изменения в ветку `main` командой `git push`.
2. Открыть GitHub → вкладка **Actions** → workflow **CI-CD**.
3. Проверить jobs `test`, `build-images` и `publish-images`.
4. После успешной публикации открыть раздел Packages репозитория или профиль владельца и проверить опубликованные образы.

Для Pull Request выполняются тесты и сборка Docker-образов, но публикация не запускается.

## Демонстрация неуспешного запуска

Чтобы показать обработку ошибки, временно изменить одно из утверждений в `services/tests/test_services.py`, например ожидаемый HTTP-код с `200` на `201`, отправить изменение в `main` и показать, что job `test` завершается ошибкой, а jobs сборки и публикации не запускаются из-за зависимости `needs: test`.

После демонстрации вернуть правильное утверждение и отправить исправление. Следующий запуск должен завершиться успешно.

## Локальный запуск тестов

```bash
pip install -r services/requirements.txt
pytest -v services/tests
```

## Примечание по архитектуре

Все пять сервисов используют общий `services/Dockerfile` и общий `services/app.py`; конкретная роль контейнера задаётся переменной окружения `SERVICE` в `docker-compose.yml`. Поэтому workflow собирает пять отдельных тегированных образов из общего Docker-контекста. При локальном запуске Compose продолжает использовать исходную конфигурацию сборки проекта.
