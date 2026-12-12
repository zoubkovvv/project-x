SHELL := /bin/bash

#TAG ?= $(shell git rev-parse --short HEAD 2>/dev/null || echo "0.0.1")
TAG ?= "0.0.1"
USER ?= zoubkovvv
REGISTRY ?= docker.io/$(USER)

RELEASE_NAME := rabbitmq-openssl-bench
CHART_PATH := ./helm/$(RELEASE_NAME)
VALUES_FILE := ./helm/my-values.yaml
NAMESPACE ?= $(RELEASE_NAME)

COMPONENTS := backend worker frontend

# === Docker ===
.PHONY: all
all: build tag push

.PHONY: build
build:
	@echo "Building images with TAG=$(TAG)..."
	@for component in $(COMPONENTS); do \
		echo "  Building $$component..."; \
		docker build -t $(RELEASE_NAME)-$$component:$(TAG) -f docker/$$component.Dockerfile .; \
	done

.PHONY: tag
tag: build
	@echo "Tagging images for $(REGISTRY)..."
	@for component in $(COMPONENTS); do \
		echo "  Tagging $$component..."; \
		docker tag $(RELEASE_NAME)-$$component:$(TAG) $(REGISTRY)/$(RELEASE_NAME)-$$component:$(TAG); \
	done

.PHONY: push
push: tag
	@echo "Pushing images to $(REGISTRY)..."
	@for component in $(COMPONENTS); do \
		echo "  Pushing $$component..."; \
		docker push $(REGISTRY)/$(RELEASE_NAME)-$$component:$(TAG); \
	done

.PHONY: login
login:
	@echo "Logging in to Docker registry..."
	docker login

.PHONY: clean
clean:
	@echo "Cleaning up local docker images..."
	@for comp in $(COMPONENTS); do \
		docker rmi $(RELEASE_NAME)-$$comp:$(TAG) 2>/dev/null || true; \
		docker rmi $(REGISTRY)/$(RELEASE_NAME)-$$comp:$(TAG) 2>/dev/null || true; \
	done

# === Helm ===
.PHONY: template
template:
	@echo "Rendering Helm template with $(VALUES_FILE)..."
	set -a && source .env && set +a && \
	helm template $(RELEASE_NAME) $(CHART_PATH) -f $(VALUES_FILE) --debug \
	--set application.secrets.RABBITMQ_USER="$$RABBITMQ_USER" \
    --set application.secrets.RABBITMQ_PASSWORD="$$RABBITMQ_PASSWORD"


.PHONY: install
install:
	@echo "Installing/Upgrading release $(RELEASE_NAME) in namespace $(NAMESPACE)..."
	set -a && source .env && set +a && \
	helm upgrade --install $(RELEASE_NAME) $(CHART_PATH) \
		-n $(NAMESPACE) \
		--create-namespace \
		-f $(VALUES_FILE) \
		--set application.secrets.RABBITMQ_USER="$$RABBITMQ_USER" \
        --set application.secrets.RABBITMQ_PASSWORD="$$RABBITMQ_PASSWORD"


.PHONY: help
help:
	@echo "  Available commands:"
	@echo "  make build     - Собрать все Docker-образы"
	@echo "  make tag       - Собрать и проставить теги с именем пользователя"
	@echo "  make push      - Собрать, тегировать и отправить в registry"
	@echo "  make login     - Выполнить docker login"
	@echo "  make template  - Отрендерить Helm-шаблоны (для отладки)"
	@echo "  make install   - Установить или обновить релиз через Helm"
	@echo "  make clean     - Удалить собранные образы из локального Docker"
	@echo "  make help      - Показать это сообщение"
	@echo ""
	@echo "💡 Вы можете переопределить тег: make push TAG=v1.2.3"
