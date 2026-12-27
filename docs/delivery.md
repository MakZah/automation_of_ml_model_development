# Доставка и эксплуатация

Учебный проект: перед развёртыванием необходимы настроенный облачный аккаунт, квоты, сетевой доступ, домен, TLS и проверка стоимости. Фактическое облачное развёртывание пока не проводилось.

## Компоненты

Нейросеть обучается в `src/models/neural_export.py`, конвертируется в ONNX и квантуется. sklearn-препроцессор сохраняется в `models/neural/neural_pipeline.pkl`, ONNX-файлы содержат только классификатор. Для API установите `MODEL_ENGINE=onnx`; по умолчанию используется прежняя модель sklearn. Две версии моделей можно распределять через `CANDIDATE_MODEL_PATH`, `AB_CANDIDATE_FRACTION` и стабильный заголовок `X-Client-Id`. Оценка A/B требует последующего сопоставления версий с отложенными метками; в логи не должны попадать персональные данные.

DVC-стадии: `prepare`, `train`, `train_neural`. Исходные данные восстанавливаются из архива, если DVC remote недоступен. Полный пример запуска:

```powershell
.venv\Scripts\Activate.ps1
pip install -r requirements-delivery.txt
python -m scripts.bootstrap_data
dvc repro
python -m src.monitoring.evidently_report --output reports/drift.html
python -m src.monitoring.evidently_report --performance --output reports/performance.html
python -m src.monitoring.concept_drift
docker build -t credit-scoring-api:local .
docker run --rm -p 8000:8000 -e MODEL_ENGINE=onnx credit-scoring-api:local
```

Отчёт drift сравнивает признаки без целевой переменной. Performance-отчёт требует проверенные истинные метки. Дрифт данных и изменение связи признаков с метками — разные явления. Скрипт `concept_drift` сравнивает долю дефолтов внутри квантильных групп AGE и LIMIT_BAL, а также ROC-AUC, F1 и recall при наличии меток. Это индикатор для исследования, а не доказательство concept drift: различия могут возникать из-за состава клиентов или размера выборки. По умолчанию reference — обучающая выборка, что может завышать базовые метрики; для реального мониторинга используйте независимые размеченные reference и current выборки. Не используйте тестовую выборку как подтверждение работы на реальном production-трафике.

## Terraform и Kubernetes

`infrastructure/terraform` содержит модули сети, Managed Kubernetes и приватного Object Storage. Доступ к частному API кластера, учётные записи, IAM-роли, CIDR, квоты и версии задаются пользователем. GPU-группа включается отдельно и увеличивает расходы. Выполнена проверка `terraform validate`; `terraform plan` и `terraform apply` в облачном аккаунте не выполнялись. Конфигурацию security groups нужно проверить для выбранной сети. Домен в Ingress — заглушка `credit.example.invalid`; перед применением настройте DNS, TLS и ограничения доступа.

Для remote state заранее создайте отдельный приватный versioned bucket. Скопируйте `backend.hcl.example`, задайте имя bucket и путь, настройте credentials вне репозитория и выполните `terraform init -backend-config=backend.hcl`. Не используйте создаваемый основным модулем bucket как несуществующий backend при первоначальной инициализации. Не коммитьте `.tfvars`, `.tfstate`, kubeconfig и секреты.

### Бесплатная локальная демонстрация S3 backend

Вместо облачного бакета можно проверить механику S3 backend на локальном SeaweedFS. Для демонстрации требуется Docker, Terraform 1.10 или новее и зависимости из `requirements-local-storage.txt`. Сервер запускается только с опубликованным на `127.0.0.1:18333` портом; данные находятся в Docker volume `credit-scoring-s3-data`. Локальные ключи создаются в игнорируемом Git файле `local/s3/credentials.json`, не отправляйте его в репозиторий. Используется закреплённый тестовый образ SeaweedFS; такая установка не является отказоустойчивым облачным хранилищем.

```powershell
pip install -r requirements-local-storage.txt
python -m scripts.local_s3
$localS3 = Get-Content local/s3/credentials.json -Raw | ConvertFrom-Json
$env:AWS_ACCESS_KEY_ID = $localS3.access
$env:AWS_SECRET_ACCESS_KEY = $localS3.secret
$env:AWS_EC2_METADATA_DISABLED = "true"
terraform -chdir=infrastructure/local-state init -backend-config=backend.hcl.example
terraform -chdir=infrastructure/local-state apply
terraform -chdir=infrastructure/local-state plan
```

Это отдельный безопасный пример с ресурсом `terraform_data`, он не изменяет конфигурацию Yandex Cloud. В локальном тесте включено версионирование бакета и S3 lockfile: состояние было записано, а после перезапуска контейнера прочитано из другого каталога Terraform. Без подписи запрос к бакету получил HTTP 403. GitHub Actions также поднимает временный S3-совместимый сервер и проверяет запись и чтение состояния из независимого каталога. Docker volume и файл ключей необходимо сохранять и резервировать самостоятельно; удаление volume удалит хранимое состояние. Команда устанавливает AWS-переменные только в текущем терминале. Сервер не предназначен для доступа из недоверенной сети или промышленной эксплуатации.

`infrastructure/monitoring` устанавливает kube-prometheus-stack и Loki с Promtail через Helm. Настройте доступ к кластеру и чартам, хранение и срок жизни логов, Grafana credentials, Alertmanager receivers и правила сети. Требуются Metrics Server и ingress-nginx. После установки CRD Prometheus можно применять `kubectl apply -k deployment/kubernetes`. Метрики, алерты и конфигурация dashboard находятся в Kubernetes-манифестах. Настройки требуют проверки в реальном кластере.

## CI/CD

`ci.yml` выполняет lint, тесты и Great Expectations. `delivery.yml` собирает frontend и backend, проверяет ONNX API и запускает Trivy. После этого в одноразовом kind-кластере GitHub Actions последовательно создаются отдельные временные пространства имён staging и production: для каждого проверяются rollout, готовность API и ответ `/predict`. Это демонстрация доставки в изолированных тестовых окружениях, не постоянные staging/production-сервисы. По умолчанию публикация образов и deploy выключены. Для включения публикации задайте repository variable `ENABLE_IMAGE_PUBLISH=true`; для deploy дополнительно `ENABLE_DEPLOY=true` и environments `staging` и `production` с отдельными secret `KUBECONFIG_BASE64`. Также необходимы права GHCR, доступ к образам, DNS/TLS и защищённое согласование production. Доставка в реальные окружения не проверена.

Локально эту же проверку можно запустить после сборки и загрузки образов `credit-scoring-api:local` и `credit-scoring-frontend:local` в Docker Desktop Kubernetes:

```powershell
python -m scripts.deployment_smoke --context docker-desktop
```

Сценарий создаёт временные пространства имён со случайными именами и удаляет только их после проверки. Для экономии ресурсов в демонстрации используется одна реплика каждого компонента, а HPA в этих временных пространствах отключается. Основное пространство имён не изменяется.

## Переобучение

DAG `airflow/dags/credit_retraining.py` еженедельно проверяет новые данные и дрифт, при новых данных или принудительном запуске обучает кандидата ONNX и проверяет ROC-AUC относительно действующей нейросети. Для запуска нужны Linux Airflow 2.10.5, общая файловая система, зависимости проекта и переменные `CREDIT_PROJECT_ROOT` и `CREDIT_CURRENT_DATA`. Данные должны содержать истинные метки и не пересекаться с holdout. Кандидат сохраняется отдельно и не заменяет обслуживаемую модель автоматически. DAG проверен в локальном контейнере Airflow на изолированной копии проекта: первая проверка запустила обучение и валидацию кандидата, повторная пропустила обучение для уже обработанного набора. Пример входящих строк синтетический; кандидат автоматически не развёртывается.

[Результаты CPU и ограничения бенчмарка](benchmark.md). [Порядок реагирования](runbook.md).

## Локальная демонстрация мониторинга и Airflow

В Docker Desktop локально установлены Prometheus, Grafana, Loki, Promtail и Metrics Server. Kubernetes ServiceMonitor собирает метрики обеих реплик API; правила Prometheus видны в интерфейсе. Promtail считает строки API, содержащие `error` без учёта регистра; правило `CreditAPIErrorLog` создаёт алерт и передаёт его в Alertmanager. Такое правило ищет текст и может давать ложные срабатывания; для эксплуатации стоит перейти на структурированные уровни логирования и уточнить пороги. В локальной демонстрации Alertmanager отправляет события в приёмник внутри кластера, который записывает названия, важность и статус алертов в журнал контейнера. Внешняя отправка не настроена. Grafana содержит панель `Credit scoring API` с метриками запросов, готовых реплик, CPU и ошибок в логах, а также источники Prometheus и Loki. Запрос логов Loki через Grafana проверен; встроенная проверка состояния Loki в этой версии Grafana выдаёт ошибку из-за несовместимости проверочного запроса со старой версией Loki. Логи и состояние мониторинга в этой учебной установке не настроены на постоянное хранение.

Для установки мониторинга в выбранный Kubernetes-контекст нужны Terraform, Helm provider, доступ к Helm-репозиториям и kubeconfig. Например, из корня проекта в PowerShell:

```powershell
# Образ credit-scoring-api:local должен быть доступен узлам кластера.
kubectl create namespace monitoring --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f deployment/monitoring/local-alert-receiver.yaml
terraform -chdir=infrastructure/monitoring init
terraform -chdir=infrastructure/monitoring apply -var "kubeconfig_path=$HOME/.kube/config" -var "local_alert_webhook_url=http://credit-local-alert-receiver.monitoring.svc:8080/alerts"
kubectl apply -k deployment/kubernetes
kubectl -n monitoring logs deployment/credit-local-alert-receiver --tail=50
```

Применяйте команды только к проверенному контексту `kubectl config current-context`. При каждом последующем Terraform apply для сохранения локального приёмника передавайте ту же переменную `local_alert_webhook_url`; без неё используется приёмник `null`. Значение переменной записывается в Terraform state, поэтому не передавайте через неё секретные URL. Локальный приёмник предназначен только для демонстрации, использует внутренний HTTP без аутентификации и не заменяет защищённую доставку оповещений. Доступ к Helm-репозиториям и Docker Hub может зависеть от сети и VPN.

Для доступа к Grafana в отдельном терминале:

```powershell
kubectl -n monitoring port-forward service/monitoring-grafana 13000:80
```

Откройте http://127.0.0.1:13000, пользователь `admin`. Пароль можно посмотреть локально, не публикуя его:

```powershell
$grafanaPassword = kubectl -n monitoring get secret monitoring-grafana -o jsonpath='{.data.admin-password}'
[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($grafanaPassword))
```

Для запуска Airflow необходимы Docker, обработанные данные и обученная нейросеть (`dvc repro`). Скрипт создаёт изолированную копию данных и модели в игнорируемом Git каталоге `local/`; он не перезаписывает существующую копию. Входящие данные демонстрационные, на основе обучающих строк, с изменённым лимитом.

```powershell
python -m scripts.prepare_airflow_local
# Если контейнер с таким именем уже запущен, сначала остановите и удалите только его:
# docker stop credit-scoring-airflow
# docker rm credit-scoring-airflow
docker compose -f deployment/docker/compose.airflow.yaml up -d --build
docker exec credit-scoring-airflow airflow dags list-import-errors -o json
docker exec credit-scoring-airflow airflow dags test credit_scoring_retraining 2026-01-01
```

Интерфейс Airflow доступен на http://127.0.0.1:18080, пользователь `admin`; пароль хранится в локальном Docker volume и выводится командой `docker exec credit-scoring-airflow cat /opt/airflow/standalone_admin_password.txt`. DAG по умолчанию приостановлен. Для корректного повторного запуска после изменений исходного кода обновите изолированную копию, сохранив нужные вам результаты предыдущих запусков.

Metrics Server проверен на локальном Docker Desktop: `kubectl top nodes` и HPA получают значения. На этом кластере проверка TLS настроена с использованием локального корневого сертификата kubelet и имени узла; после пересоздания кластера IP и сертификат могут измениться, и эту настройку потребуется повторить. Фактическое увеличение числа реплик под нагрузкой не проверялось.

## Границы проверки

- Работающие мониторинг и Airflow проверены локально. Алерты по метрикам и логам настроены, но внешние каналы Alertmanager не настроены: для реальных уведомлений необходим получатель.
- Облачные ресурсы, постоянные staging/production-сервисы и конфигурация NetworkPolicy на CNI с её поддержкой не проверены. Изолированная локальная демонстрация staging и production выполнена; автоматическая проверка в CI запускается в одноразовом кластере.
- A/B-маршрутизация реализована, но не проведён эксперимент с реальными клиентами и подтверждёнными исходами. Нет результатов реальных production-тестов, облачных CPU/GPU-инстансов и проверки безопасности развёрнутой системы.
