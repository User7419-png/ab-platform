#!/bin/bash

echo "🚀 Начинаю полную перезагрузку окружения LOTTY..."

echo "📥 Остановка контейнеров и очистка Volume..."
docker compose down -v

echo "🏗️ Сборка и запуск контейнеров..."
docker compose up -d --build

echo "⏳ Ожидание готовности базы данных..."
sleep 1

echo "🌱 Наполнение базы тестовыми данными (B1-1)..."
docker exec lotty_api python seed_data.py

echo "✅ Готово! API доступно на http://localhost:8000"
echo "📊 Метрики: http://localhost:8000/metrics"
