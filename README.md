# Tarea 4: Juego (un stage de la pelea contra muffet)
## Existen 2 mounstros: araña (pega 1) y dona (pega 2)

## Para levantar el proyecto:
docker compose up -d --build
(En linux me hizo hacer un docker daemon pero despues con newgrp docker post agregarlo a la ejecución automática ya no es necesario)

## Porsiacaso siempre se hace:

python manage.py migrate

## Para poblar con personajes:

python poblar_corazones.py
y
python poblar_mounstros.py

## Y se va a la url:

http://localhost:8000

# ** (No borré el juego del laberinto, pero, esta url deberia redireccionar directamente al juego nuevo sin pasar por la lista de urls). **
