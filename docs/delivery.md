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

`infrastructure/monitoring` устанавливает kube-prometheus-stack и Loki с Promtail через Helm. Настройте доступ к кластеру и чартам, хранение и срок жизни логов, Grafana credentials, Alertmanager receivers и правила сети. Требуются Metrics Server и ingress-nginx. После установки CRD Prometheus можно применять `kubectl apply -k deployment/kubernetes`. Метрики, алерты и конфигурация dashboard находятся в Kubernetes-манифестах. Настройки требуют проверки в реальном кластере.

## CI/CD

`ci.yml` выполняет lint, тесты и Great Expectations. `delivery.yml` собирает frontend и backend, проверяет ONNX API и запускает Trivy. По умолчанию публикация образов и deploy выключены. Для включения публикации задайте repository variable `ENABLE_IMAGE_PUBLISH=true`; для deploy дополнительно `ENABLE_DEPLOY=true` и environments `staging` и `production` с отдельными secret `KUBECONFIG_BASE64`. Также необходимы права GHCR, доступ к образам, DNS/TLS и защищённое согласование production. Доставка в реальные окружения не проверена.

## Переобучение

DAG `airflow/dags/credit_retraining.py` еженедельно проверяет новые данные и дрифт, при новых данных или принудительном запуске обучает кандидата ONNX и проверяет ROC-AUC относительно действующей нейросети. Для запуска нужны Linux Airflow 2.10.5, общая файловая система, зависимости проекта и переменные `CREDIT_PROJECT_ROOT` и `CREDIT_CURRENT_DATA`. Данные должны содержать истинные метки и не пересекаться с holdout. Кандидат сохраняется отдельно и не заменяет обслуживаемую модель автоматически. В работающем Airflow DAG ещё не проверялся.

[Результаты CPU и ограничения бенчмарка](benchmark.md). [Порядок реагирования](runbook.md).

## Границы проверки

- В локальном Kubernetes проверены две реплики API и frontend и ответ ONNX API через Service. Metrics Server отсутствует, поэтому работа HPA не подтверждена; конфигурация NetworkPolicy не проверена на CNI с её поддержкой.
- В Kubernetes пока не установлены Prometheus, Grafana и Loki; шаблоны подготовлены и Terraform проверен синтаксически. Alertmanager receivers и алерты по логам ещё необходимо настроить в целевом окружении.
- Airflow DAG подготовлен, но в работающем Airflow не запускался. Сборка и доставка на GitHub Actions требуют проверки после публикации, а staging/production — после подключения отдельных окружений.
- A/B-маршрутизация реализована, но не проведён эксперимент с реальными клиентами и подтверждёнными исходами. Нет результатов реальных production-тестов, облачных CPU/GPU-инстансов и проверки безопасности развёрнутой системы.
