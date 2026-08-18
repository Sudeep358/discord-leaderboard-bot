.PHONY: install run docker-build docker-up docker-down

install:
	pip install -r requirements.txt

run:
	python bot.py

docker-build:
	docker compose build

docker-up:
	docker compose up -d

docker-down:
	docker compose down