SHELL := /bin/bash

TAG ?= $(shell git rev-parse --short HEAD 2>/dev/null || echo "0.0.1")
USER ?= zoubkovvv
REGISTRY ?= docker.io/$(USER)

RELEASE_NAME := rabbitmq-openssl-bench
CHART_PATH := ./helm/$(RELEASE_NAME)

VALUES_FILE ?= ./helm/$(ENV)-values.yaml
NAMESPACE ?= $(RELEASE_NAME)-$(ENV)

ENV ?= dev
ENV_FILE := .env.$(ENV)

COMPONENTS := backend worker frontend

# === Docker ===
# === Docker all ===
.PHONY: all
all: build tag push ## Собрать все Docker-образы, проставить теги и запушить


# === Docker build ===
.PHONY: build
build:  ## Собрать все Docker-образы
	@echo "Building images with TAG=$(TAG)..."
	@for component in $(COMPONENTS); do \
		echo "  Building $$component..."; \
		docker build -t $(RELEASE_NAME)-$$component:$(TAG) -f docker/$$component.Dockerfile .; \
	done


# === Docker tag ===
.PHONY: tag
tag: ## Проставить теги (переопределить тег: make push TAG=v1.2.3)
	@echo "Tagging images for $(REGISTRY)..."
	@for component in $(COMPONENTS); do \
		echo "  Tagging $$component..."; \
		docker tag $(RELEASE_NAME)-$$component:$(TAG) $(REGISTRY)/$(RELEASE_NAME)-$$component:$(TAG); \
	done


# === Docker push ===
.PHONY: push
push: ## Отправить в registry
	@echo "Pushing images to $(REGISTRY)..."
	@for component in $(COMPONENTS); do \
		echo "  Pushing $$component..."; \
		docker push $(REGISTRY)/$(RELEASE_NAME)-$$component:$(TAG); \
	done


# === Docker login ===
.PHONY: login
login: ## Выполнить docker login
	@echo "Logging in to Docker registry..."
	docker login


# === Docker clean ===
.PHONY: clean
clean: ## Удалить собранные образы из локального Docker
	@echo "Cleaning up local docker images..."
	@for comp in $(COMPONENTS); do \
		docker rmi $(RELEASE_NAME)-$$comp:$(TAG) 2>/dev/null || true; \
		docker rmi $(REGISTRY)/$(RELEASE_NAME)-$$comp:$(TAG) 2>/dev/null || true; \
	done


# === Helm ===
# === Helm template ===
.PHONY: template
template: ## Отрендерить Helm-шаблоны (для отладки)
	@echo  "Rendering Helm templates for ENV=$(ENV) using $(ENV_FILE) with $(VALUES_FILE)..."
	@if [ ! -f $(ENV_FILE) ]; then echo "Error: $(ENV_FILE) not found!"; exit 1; fi 
	@set -a && source $(ENV_FILE) && set +a && \
	helm template $(RELEASE_NAME) $(CHART_PATH) \
	-f $(VALUES_FILE) --debug \
    -n $(NAMESPACE) \
	--set application.secrets.RABBITMQ_USER="$$RABBITMQ_USER" \
    --set application.secrets.RABBITMQ_PASSWORD="$$RABBITMQ_PASSWORD" \
	--set application.backend.image.tag="$(TAG)" \
	--set application.frontend.image.tag="$(TAG)" \
	--set application.worker.image.tag="$(TAG)"


# === Helm install ===
.PHONY: install
install: ## Установить или обновить релиз через Helm (переопределить namespace: make install NAMESPACE=my-namespace)
	@echo "Installing/Upgrading release $(RELEASE_NAME) in namespace $(NAMESPACE) for ENV=$(ENV) using $(ENV_FILE) with $(VALUES_FILE)..."
	@if [ ! -f $(ENV_FILE) ]; then echo "Error: $(ENV_FILE) not found!"; exit 1; fi 
	@set -a && source $(ENV_FILE) && set +a && \
	helm upgrade --install $(RELEASE_NAME) $(CHART_PATH) \
		-n $(NAMESPACE) \
		--create-namespace \
		-f $(VALUES_FILE) \
		--set application.secrets.RABBITMQ_USER="$$RABBITMQ_USER" \
                --set application.secrets.RABBITMQ_PASSWORD="$$RABBITMQ_PASSWORD" \
		--set application.backend.image.tag="$(TAG)" \
		--set application.frontend.image.tag="$(TAG)" \
		--set application.worker.image.tag="$(TAG)"


# === Help ===
.PHONY: help
help: ## Показать это сообщение
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-15s\033[0m %s\n", $$1, $$2}'
