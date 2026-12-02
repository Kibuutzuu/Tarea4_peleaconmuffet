import os
import random
import json
import cv2
import numpy as np
from django.shortcuts import render, get_object_or_404
from django.http import HttpResponse, JsonResponse
from django.views.decorators.http import require_POST
from backend.models import Personaje, PersonajeSeleccionado, Corazon, CorazonSeleccionado, Araña, Donut
from backend.generar_imagen.Jugador import Jugador

W = 1000
H = 500
PATH = os.getcwd()

# --- ALGORITMO DE COLISIÓN (OPCIÓN 1: ANCHO Y ALTO) ---
def verificar_colision_aabb(r1_x, r1_y, r1_ancho, r1_alto, r2_x, r2_y, r2_ancho, r2_alto):
    # R1 está a la izquierda de R2
    if r1_x + r1_ancho <= r2_x:
        return False  
    
    # R1 está a la derecha de R2
    if r1_x >= r2_x + r2_ancho:
        return False  
    
    # R1 está arriba de R2
    if r1_y + r1_alto <= r2_y:
        return False  
    
    # R1 está abajo de R2
    if r1_y >= r2_y + r2_alto:
        return False  
    
    # Si no se cumple ninguna de las anteriores, hay colisión
    return True

# --- 1. FUNCIÓN PARA GENERAR EL LABERINTO ALEATORIO (Matriz) ---
def crear_matriz_laberinto(ancho_celdas, alto_celdas):
    w = ancho_celdas if ancho_celdas % 2 != 0 else ancho_celdas + 1
    h = alto_celdas if alto_celdas % 2 != 0 else alto_celdas + 1
    
    grid = [[1 for _ in range(w)] for _ in range(h)]
    
    def obtener_vecinos(x, y):
        vecinos = []
        direcciones = [(0, -2), (0, 2), (-2, 0), (2, 0)]
        for dx, dy in direcciones:
            nx, ny = x + dx, y + dy
            if 0 < nx < w - 1 and 0 < ny < h - 1:
                if grid[ny][nx] == 1:
                    vecinos.append((nx, ny, dx // 2, dy // 2))
        return vecinos

    stack = [(1, 1)]
    grid[1][1] = 0

    while stack:
        x, y = stack[-1]
        vecinos = obtener_vecinos(x, y)
        if vecinos:
            nx, ny, pdx, pdy = random.choice(vecinos)
            grid[y + pdy][x + pdx] = 0
            grid[ny][nx] = 0
            stack.append((nx, ny))
        else:
            stack.pop()
            
    return grid

# --- 2. FUNCIÓN PARA DIBUJAR LAS LÍNEAS DEL LABERINTO EN OPENCV ---
def dibujar_laberinto_en_imagen(img, grid):
    filas = len(grid)
    cols = len(grid[0])
    
    cell_w = W / cols
    cell_h = H / filas
    
    color_pared = (100, 200, 100) # Verde BGR
    paredes = []
    for y in range(filas):
        for x in range(cols):
            if grid[y][x] == 1: # Si es pared, dibujamos el bloque/línea
                pt1 = (int(x * cell_w), int(y * cell_h))
                pt2 = (int((x + 1) * cell_w), int((y + 1) * cell_h))
                
                # Guardamos las coordenadas en píxeles: [x, y, ancho, alto]
                ancho_p = pt2[0] - pt1[0]
                alto_p = pt2[1] - pt1[1]
                paredes.append([pt1[0], pt1[1], ancho_p, alto_p])
                
                cv2.rectangle(img, pt1, pt2, color_pared, -1)
    return paredes  # Ahora retorna la lista de rectángulos de las paredes


# --- ENDPOINT 1: Selección de personaje (Vista HTML) ---
def seleccion_personaje(request):
    personajes_db = Personaje.objects.all()
    personajes = []
    
    for p in personajes_db:
        foo = {
            "id": p.id,
            "nombre": p.nombre,
            "imagen_url": p.imagen.url
        }
        personajes.append(foo)
        
    ps = PersonajeSeleccionado.objects.first()
    personaje_seleccionado = None
    if ps and ps.seleccionado:
        personaje_seleccionado = {
            "nombre": ps.seleccionado.nombre,
            "imagen_url": ps.seleccionado.imagen.url
        }
    
    return render(request, "seleccion_personaje.html", {
        "personajes": personajes, 
        "personaje_seleccionado": personaje_seleccionado
    })


# --- ENDPOINT 2: Guardar personaje seleccionado (POST) ---
@require_POST
def seleccionar_personaje(request, id):
    personaje = get_object_or_404(Personaje, id=id)
    ps = PersonajeSeleccionado.objects.first()
    if ps:
        ps.seleccionado = personaje
        ps.save()
    else:
        PersonajeSeleccionado.objects.create(seleccionado=personaje)
    return JsonResponse({"id": personaje.id, "nombre": personaje.nombre})


# --- ENDPOINT 3: Generador de imagen con OpenCV y laberinto aleatorio ---
def generar_imagen(request):
    ancho_celda = 30
    alto_celda = 15
    ps = PersonajeSeleccionado.objects.first()
    if not ps or not ps.seleccionado:
        return HttpResponse("No hay personaje seleccionado", status=400)
        
    p = ps.seleccionado
    jugador = Jugador(p, velocidad=int(W / ancho_celda))
    clave = request.GET.get("tecla", "")
    
    # Cargar imagen del personaje
    try:
        personaje = cv2.imread(PATH + p.imagen.url)
        personaje = cv2.resize(personaje, (int(W / ancho_celda) - 2, int(H / alto_celda) - 2))
    except Exception:
        personaje = np.zeros((40, 40, 3), dtype=np.uint8)

    # Generar un nuevo laberinto aleatorio en la sesión si no existe o se solicita reiniciar
    if 'laberinto' not in request.session or request.GET.get("nuevo_juego") == "1":
        request.session['laberinto'] = crear_matriz_laberinto(ancho_celda, alto_celda)
        request.session['pos_x'] = int(W / ancho_celda)  # Posición inicial segura
        request.session['pos_y'] = int(H / alto_celda)

    laberinto_grid = request.session['laberinto']

    # Recuperar posición actual
    x = request.session.get('pos_x', int(W / ancho_celda))
    y = request.session.get('pos_y', int(H / alto_celda))
    
    img = np.full((H, W, 3), 255, dtype=np.uint8)

    paredes = dibujar_laberinto_en_imagen(img, laberinto_grid)

    if clave:
        h_pers, w_pers = personaje.shape[:2]

        temp_x, temp_y = jugador.movimiento_personaje(clave)
        dx = temp_x - x
        dy = temp_y - y

        nuevo_x = x + dx
        if dx != 0:
            mejor_x = nuevo_x
            colision_x = False
            for px, py, p_ancho, p_alto in paredes:
                if verificar_colision_aabb(nuevo_x, y, w_pers, h_pers, px, py, p_ancho, p_alto):
                    if dx > 0:
                        candidato = px - w_pers
                        if not colision_x or candidato < mejor_x:
                            mejor_x = candidato
                            colision_x = True
                    elif dx < 0:
                        candidato = px + p_ancho
                        if not colision_x or candidato > mejor_x:
                            mejor_x = candidato
                            colision_x = True
            if colision_x:
                nuevo_x = mejor_x
        x = nuevo_x

        nuevo_y = y + dy
        if dy != 0:
            mejor_y = nuevo_y
            colision_y = False
            for px, py, p_ancho, p_alto in paredes:
                if verificar_colision_aabb(x, nuevo_y, w_pers, h_pers, px, py, p_ancho, p_alto):
                    if dy > 0:
                        candidato = py - h_pers
                        if not colision_y or candidato < mejor_y:
                            mejor_y = candidato
                            colision_y = True
                    elif dy < 0:
                        candidato = py + p_alto
                        if not colision_y or candidato > mejor_y:
                            mejor_y = candidato
                            colision_y = True
            if colision_y:
                nuevo_y = mejor_y
        y = nuevo_y

        request.session['pos_x'] = x
        request.session['pos_y'] = y
        
    p.x = x
    p.y = y
    p.save()

    # Dibujar el tesoro/meta (opcional de referencia)
    tx, ty = 850, 250
    cv2.rectangle(img, (tx, ty), (tx + 40, ty + 40), (0, 0, 255), -1)

    # Dibujar personaje encima
    h_pers, w_pers = personaje.shape[:2]
    img[y:y+h_pers, x:x+w_pers] = personaje
    
    ok, buffer = cv2.imencode(".jpg", img)
    return HttpResponse(buffer.tobytes(), content_type="image/jpeg")


# --- ENDPOINT 4: Tablero de juego (Vista HTML) ---
def tablero(request):
    return render(request, "tablero.html")


# --- ENDPOINT 5: Selección de corazón (Vista HTML) ---
def seleccion_corazon(request):
    for key in ['muffet_heart_lane', 'muffet_heart_x', 'corazon_estado', 'muffet_heart_img', 'muffet_heart_id']:
        if key in request.session:
            del request.session[key]
    request.session.modified = True

    corazones_db = Corazon.objects.all()
    corazones = []

    for c in corazones_db:
        vida_max = c.vida + 2 if c.nombre == 'Perseverancia' else c.vida
        foo = {
            "id": c.id,
            "nombre": c.nombre,
            "imagen_url": c.imagen.url if c.imagen else "",
            "vida_efectiva": c.vida_efectiva,
            "vida_max": vida_max,
            "vida_display": f"{vida_max}/{vida_max}",
            "puede_bloquear": c.puede_bloquear,
        }
        corazones.append(foo)

    cs = CorazonSeleccionado.objects.first()
    corazon_seleccionado = None
    if cs and cs.seleccionado:
        c = cs.seleccionado
        vida_max = c.vida + 2 if c.nombre == 'Perseverancia' else c.vida
        corazon_seleccionado = {
            "id": c.id,
            "nombre": c.nombre,
            "imagen_url": c.imagen.url if c.imagen else "",
            "vida_efectiva": c.vida_efectiva,
            "vida_max": vida_max,
            "vida_display": f"{vida_max}/{vida_max}",
            "puede_bloquear": c.puede_bloquear,
        }

    return render(request, "seleccion_corazon.html", {
        "corazones": corazones,
        "corazon_seleccionado": corazon_seleccionado
    })


# --- ENDPOINT 6: Guardar corazón seleccionado (POST) ---
@require_POST
def seleccionar_corazon(request, id):
    corazon = get_object_or_404(Corazon, id=id)
    cs = CorazonSeleccionado.objects.first()
    if cs:
        cs.seleccionado = corazon
        cs.save()
    else:
        CorazonSeleccionado.objects.create(seleccionado=corazon)
    return JsonResponse({"id": corazon.id, "nombre": corazon.nombre})


def _get_corazon_estado(request):
    """Obtiene el estado del corazón desde sesión o BD."""
    estado = request.session.get('corazon_estado')
    if estado:
        # vida_max ya guardado
        return estado

    # Fallback: leer de BD (CorazonSeleccionado) o tomar el primero disponible
    cs = CorazonSeleccionado.objects.first()
    if cs and cs.seleccionado:
        c = cs.seleccionado
    else:
        # Tomar el primer corazón de la lista (sin hardcodear ID)
        c = Corazon.objects.first()
        if not c:
            return None
    vida_max = c.vida + 2 if c.nombre == 'Perseverancia' else c.vida
    # Vida inicial = vida_max (efectiva), guardar vida_base para referencia
    estado = {
        'id': c.id,
        'nombre': c.nombre,
        'vida': vida_max,
        'vida_max': vida_max,
        'vida_base': c.vida,
        'puede_bloquear': c.puede_bloquear,
        'imagen_url': c.imagen.url if c.imagen else "",
    }
    request.session['corazon_estado'] = estado
    request.session.modified = True
    return estado


def _actualizar_corazon_estado(request, updates):
    """Actualiza el estado del corazón en sesión."""
    estado = request.session.get('corazon_estado', {})
    estado.update(updates)
    # NO recalcular vida_max aquí - ya está guardado en estado['vida_max']
    # estado['vida'] ya es la vida efectiva actual
    request.session['corazon_estado'] = estado
    request.session.modified = True
    return estado


# --- ENDPOINT 7: Vista del juego (HTML) ---
def juego(request):
    return render(request, "juego.html", {})


# --- ENDPOINT 8: Recibir daño (POST) - usa sesión, no BD ---
@require_POST
def recibir_dano_corazon(request):
    import json
    try:
        data = json.loads(request.body)
        dano = int(data.get('dano', 1))
    except (json.JSONDecodeError, ValueError):
        return JsonResponse({"error": "dano inválido"}, status=400)

    estado = _get_corazon_estado(request)
    if not estado:
        return JsonResponse({"error": "no hay corazón seleccionado"}, status=400)

    if estado['puede_bloquear']:
        # Gasta el bloqueo
        _actualizar_corazon_estado(request, {'puede_bloquear': False})
        return JsonResponse({
            "bloqueado": True,
            "vida": estado['vida_efectiva'],
            "puede_bloquear": False,
        })
    else:
        # Recibe daño
        nueva_vida = max(0, estado['vida'] - dano)
        _actualizar_corazon_estado(request, {'vida': nueva_vida})
        return JsonResponse({
            "bloqueado": False,
            "vida": nueva_vida + (2 if estado['nombre'] == 'Perseverancia' else 0),
            "muerto": nueva_vida <= 0,
        })


# --- ENDPOINT 9: Obtener stats actuales del corazón (GET) ---
def obtener_stats_corazon(request):
    """Devuelve el estado actual del corazón desde la sesión o BD."""
    estado = request.session.get('corazon_estado')
    if not estado:
        # Fallback: leer de BD (CorazonSeleccionado) o tomar el primero disponible
        cs = CorazonSeleccionado.objects.first()
        if cs and cs.seleccionado:
            c = cs.seleccionado
        else:
            # Tomar el primer corazón de la lista (sin hardcodear ID)
            c = Corazon.objects.first()
            if not c:
                return JsonResponse({"error": "no hay corazones en BD"}, status=404)
        vida_max = c.vida + 2 if c.nombre == 'Perseverancia' else c.vida
        estado = {
            'id': c.id,
            'nombre': c.nombre,
            'vida': vida_max,
            'vida_max': vida_max,
            'vida_base': c.vida,
            'puede_bloquear': c.puede_bloquear,
            'imagen_url': c.imagen.url if c.imagen else "",
        }
        request.session['corazon_estado'] = estado
        request.session.modified = True

    # Usar vida_max guardado directamente (no recalcular desde estado['vida'])
    vida_max = estado.get('vida_max', estado['vida'])
    vida_actual = estado.get('vida', vida_max)
    return JsonResponse({
        "id": estado['id'],
        "nombre": estado['nombre'],
        "vida": vida_actual,
        "vida_max": vida_max,
        "vida_display": f"{vida_actual}/{vida_max}",
        "puede_bloquear": estado['puede_bloquear'],
        "imagen_url": estado.get('imagen_url', ''),
    })


# =============================================================================
# MONSTER MANAGEMENT (Muffet Web) - Persistidos en sesión
# =============================================================================

MONSTER_SPEED = 10  # píxeles por frame (era 8)
MONSTER_SPAWN_CHANCE = 0.2  # 20% chance por frame de spawnear uno
MONSTER_SIZE = (40, 40)  # ancho, alto
MIN_SPAWN_GAP = 180  # px mínimos entre monstruos en el mismo carril (evita amontonamiento)

def _load_monster_images(request):
    """Carga y cachea las imágenes de monstruos en la sesión."""
    if 'monster_img_araña' not in request.session:
        # Cargar araña.png
        araña_path = PATH + '/static/araña.png'
        try:
            img = cv2.imread(araña_path)
            if img is not None:
                img = cv2.resize(img, MONSTER_SIZE)
                request.session['monster_img_araña'] = img.tolist()
            else:
                raise Exception("No se pudo cargar")
        except Exception:
            # Fallback: rectángulo azul
            fallback = np.zeros((MONSTER_SIZE[1], MONSTER_SIZE[0], 3), dtype=np.uint8)
            fallback[:] = (100, 100, 255)
            request.session['monster_img_araña'] = fallback.tolist()
        request.session.modified = True

    if 'monster_img_donut' not in request.session:
        # Cargar donut.png
        donut_path = PATH + '/static/donut.png'
        try:
            img = cv2.imread(donut_path)
            if img is not None:
                img = cv2.resize(img, MONSTER_SIZE)
                request.session['monster_img_donut'] = img.tolist()
            else:
                raise Exception("No se pudo cargar")
        except Exception:
            # Fallback: rectángulo naranja
            fallback = np.zeros((MONSTER_SIZE[1], MONSTER_SIZE[0], 3), dtype=np.uint8)
            fallback[:] = (0, 165, 255)
            request.session['monster_img_donut'] = fallback.tolist()
        request.session.modified = True

    return (
        np.array(request.session['monster_img_araña'], dtype=np.uint8),
        np.array(request.session['monster_img_donut'], dtype=np.uint8)
    )

def _get_monsters(request):
    """Obtiene la lista de monstruos activos desde la sesión."""
    monsters = request.session.get('muffet_monsters', [])
    return monsters

def _save_monsters(request, monsters):
    """Guarda la lista de monstruos en la sesión."""
    request.session['muffet_monsters'] = monsters
    request.session.modified = True

def _spawn_monster(request, lane_y_dict):
    """Crea un nuevo monstruo (Araña o Donut) en el carril derecho."""
    import random

    # Elegir tipo aleatorio: 60% Araña, 40% Donut
    if random.random() < 0.6:
        monster_type = 'araña'
        dano = 1
    else:
        monster_type = 'donut'
        dano = 2

    # Elegir carril aleatorio
    lane = random.choice([-1, 0, 1])
    y = lane_y_dict[lane] - MONSTER_SIZE[1] // 2
    x = 400  # Empezar desde el borde derecho (frame_w)
    # Velocidad aleatoria por monstruo: 10-15
    speed = random.randint(10, 15)

    monster = {
        'id': f"{monster_type}_{random.randint(1000, 9999)}_{int(time.time() * 1000)}",
        'type': monster_type,
        'x': x,
        'y': y,
        'lane': lane,
        'dano': dano,
        'speed': speed,
        'width': MONSTER_SIZE[0],
        'height': MONSTER_SIZE[1],
    }
    return monster

def _update_monsters(monsters, heart_x, heart_y, heart_w, heart_h):
    """Actualiza posiciones de monstruos, detecta colisiones con el corazón.
    Retorna: (monsters_actualizados, dano_total, monsters_eliminados_info)
    """
    frame_w = 400
    surviving = []
    dano_total = 0
    eliminados = []

    for m in monsters:
        # Normalizar size por si vienen de sesión antigua (30x30 -> 40x40)
        m['width'] = MONSTER_SIZE[0]
        m['height'] = MONSTER_SIZE[1]
        # Velocidad por monstruo (fallback para sesiones viejas)
        speed = m.get('speed', MONSTER_SPEED)

        # Mover hacia la izquierda
        m['x'] -= speed

        # Verificar colisión con corazón (AABB simple)
        mx, my = m['x'], m['y']
        mw, mh = m['width'], m['height']

        colision = (mx < heart_x + heart_w and
                    heart_x < mx + mw and
                    my < heart_y + heart_h and
                    heart_y < my + mh)

        if colision:
            # Colisión: aplicar daño y eliminar monstruo
            dano_total += m['dano']
            eliminados.append({'type': m['type'], 'dano': m['dano'], 'lane': m['lane']})
        elif mx + mw > 0:
            # Todavía en pantalla, mantener
            surviving.append(m)
        # Si mx + mw <= 0, salió por la izquierda -> eliminar sin daño

    return surviving, dano_total, eliminados

def _draw_monsters(img, monsters, araña_img, donut_img):
    """Dibuja todos los monstruos en la imagen usando sus sprites."""
    for m in monsters:
        x, y = m['x'], m['y']
        if m['type'] == 'araña':
            monster_img = araña_img
        else:
            monster_img = donut_img
        # Usar el shape REAL de la imagen (maneja monstruos viejos en sesión con size distinto)
        h, w = monster_img.shape[:2]
        # Dibujar imagen del monstruo
        if 0 <= x < img.shape[1] - w and 0 <= y < img.shape[0] - h:
            img[y:y+h, x:x+w] = monster_img


def _draw_game_over(frame_w, frame_h):
    """Dibuja frame fijo de 'HAS PERDIDO' y lo retorna como HttpResponse."""
    img = np.zeros((frame_h, frame_w, 3), dtype=np.uint8)
    # Fondo oscuro con tono rojizo
    img[:] = (30, 20, 40)

    # Texto principal centrado
    font = cv2.FONT_HERSHEY_SIMPLEX
    text = "HAS PERDIDO"
    font_scale = 1.8
    thickness = 4
    (text_w, text_h), _ = cv2.getTextSize(text, font, font_scale, thickness)
    text_x = (frame_w - text_w) // 2
    text_y = (frame_h + text_h) // 2

    # Sombra del texto
    cv2.putText(img, text, (text_x + 3, text_y + 3), font, font_scale, (0, 0, 0), thickness + 1)
    # Texto principal en rojo
    cv2.putText(img, text, (text_x, text_y), font, font_scale, (0, 0, 255), thickness)

    ok, buffer = cv2.imencode(".jpg", img)
    response = HttpResponse(buffer.tobytes(), content_type="image/jpeg")
    response['X-Game-Over'] = '1'
    return response

import time  # para timestamps en IDs

# --- ENDPOINT 10: Generar imagen CV2 estilo Muffet (3 líneas moradas + corazón + cupcake animado + MONSTRUOS) ---
def generar_muffet_web(request):
    """Genera una imagen con 3 líneas moradas horizontales, corazón movible, cupcake animado y monstruos que se mueven de derecha a izquierda.
    Colisión simple: si monstruo toca corazón -> aplica daño (araña=1, donut=2) y elimina monstruo.
    """
    frame_w = 400
    frame_h = 300

    # 0. NUEVO JUEGO: limpiar estado si es primera vez o se pide reinicio (nuevo_juego=1)
    if request.GET.get("nuevo_juego") == "1" or 'muffet_initialized' not in request.session:
        # Limpiar todo lo relacionado con muffet (incluye vida del corazón)
        for key in ['muffet_monsters', 'muffet_last_collision', 'muffet_heart_lane', 'muffet_heart_x',
                    'cupcake_flag', 'cupcake_img_1', 'cupcake_img_2',
                    'monster_img_araña', 'monster_img_donut', 'muffet_game_over',
                    'corazon_estado']:
            request.session.pop(key, None)
        request.session['muffet_initialized'] = True
        request.session.modified = True

    # 0b. GAME OVER PERSISTENTE: si ya perdió, mostrar pantalla y no ejecutar lógica del juego
    if request.session.get('muffet_game_over', False):
        return _draw_game_over(frame_w, frame_h)

    # 1. Leer corazón seleccionado DEL MODELO (con fallback al primero)
    cs = CorazonSeleccionado.objects.first()
    if cs and cs.seleccionado:
        c = cs.seleccionado
    else:
        c = Corazon.objects.first()
        if not c:
            return HttpResponse("No hay corazones en BD", status=400)

    imagen_url = c.imagen.url if c.imagen else ""

    # 2. Cargar imagen del corazón (cache en sesión con invalidación por ID)
    cached_heart_id = request.session.get('muffet_heart_id')
    if cached_heart_id != c.id or 'muffet_heart_img' not in request.session:
        heart_img_data = None
        if imagen_url:
            try:
                heart_img = cv2.imread(PATH + imagen_url)
                if heart_img is not None:
                    heart_img = cv2.resize(heart_img, (20, 20))
                    heart_img_data = heart_img.tolist()
            except Exception:
                pass
        if heart_img_data is None:
            heart_img_data = np.zeros((20, 20, 3), dtype=np.uint8)
            heart_img_data[:] = (0, 0, 255)
            heart_img_data = heart_img_data.tolist()
        request.session['muffet_heart_img'] = heart_img_data
        request.session['muffet_heart_id'] = c.id
        request.session.modified = True

    heart_img = np.array(request.session['muffet_heart_img'], dtype=np.uint8)

    # 3. Cupcake animado (alterna entre dos frames)
    cupcake_flag = request.session.get('cupcake_flag', True)
    cupcake_flag = not cupcake_flag
    request.session['cupcake_flag'] = cupcake_flag
    request.session.modified = True

    cupcake_key = 'cupcake_img_1' if cupcake_flag else 'cupcake_img_2'
    if cupcake_key not in request.session:
        cupcake_filename = 'cupstand.png' if cupcake_flag else 'cupstand2.png'
        cupcake_path = PATH + '/static/' + cupcake_filename
        cupcake_img_data = None
        try:
            cupcake_img = cv2.imread(cupcake_path)
            if cupcake_img is not None:
                h, w = cupcake_img.shape[:2]
                new_w = 120
                new_h = int(h * new_w / w)
                cupcake_img = cv2.resize(cupcake_img, (new_w, new_h))
                cupcake_img_data = cupcake_img.tolist()
        except Exception:
            pass
        if cupcake_img_data is None:
            cupcake_img_data = np.zeros((180, 120, 3), dtype=np.uint8)
            cupcake_img_data[:] = (255, 100, 100)
            cupcake_img_data = cupcake_img_data.tolist()
        request.session[cupcake_key] = cupcake_img_data
        request.session.modified = True

    cupcake_img = np.array(request.session[cupcake_key], dtype=np.uint8)

    # 4. Estado runtime del corazón (carril y posición X fija)
    if 'muffet_heart_lane' not in request.session:
        request.session['muffet_heart_lane'] = 0
    if 'muffet_heart_x' not in request.session:
        request.session['muffet_heart_x'] = 50

    current_lane = request.session['muffet_heart_lane']
    heart_x = request.session['muffet_heart_x']

    # 5. Sistema de carriles (3 líneas fijas)
    lane_y = {
        -1: frame_h // 4,      # 75
        0: frame_h // 2,       # 150
        1: 3 * frame_h // 4,   # 225
    }

    # 6. Leer tecla y actualizar carril
    clave = request.GET.get("tecla", "").lower()
    if clave in ('w', 'arrowup', 'up'):
        if current_lane > -1:
            current_lane -= 1
            request.session['muffet_heart_lane'] = current_lane
            request.session.modified = True
    if clave in ('s', 'arrowdown', 'down'):
        if current_lane < 1:
            current_lane += 1
            request.session['muffet_heart_lane'] = current_lane
            request.session.modified = True

    # 7. Calcular Y real centrado en la línea
    heart_y = lane_y[current_lane] - heart_img.shape[0] // 2
    h_h, w_h = heart_img.shape[:2]

    # 8. GESTIÓN DE MONSTRUOS
    # 8a. Obtener monstruos actuales de la sesión
    monsters = _get_monsters(request)

    # 8b. Spawn aleatorio de nuevo monstruo (desde la derecha) - CON ESPACIADO
    import random
    if random.random() < MONSTER_SPAWN_CHANCE:
        # Elegir carril primero para verificar espacio
        candidate_lane = random.choice([-1, 0, 1])
        # Verificar si hay monstruo en ese carril muy cerca del borde derecho (spawn zone)
        spawn_blocked = False
        for m in monsters:
            if m['lane'] == candidate_lane and m['x'] > (400 - MIN_SPAWN_GAP):
                spawn_blocked = True
                break
        if not spawn_blocked:
            new_monster = _spawn_monster(request, lane_y)
            # Forzar el carril elegido (ya validado con espacio)
            new_monster['lane'] = candidate_lane
            new_monster['y'] = lane_y[candidate_lane] - MONSTER_SIZE[1] // 2
            monsters.append(new_monster)

    # 8c. Actualizar monstruos: mover, detectar colisiones con corazón, limpiar los que salen
    monsters, dano_total, eliminados = _update_monsters(
        monsters, heart_x, heart_y, w_h, h_h
    )

    # 8d. Si hubo colisión, aplicar daño al corazón en sesión
    colision_ocurrio = False
    colision_info = None
    if dano_total > 0:
        colision_ocurrio = True
        colision_info = {
            'dano': dano_total,
            'eliminados': eliminados,  # lista de dicts con type, dano, lane
        }
        estado = _get_corazon_estado(request)
        if estado:
            # Verificar bloqueo primero
            if estado.get('puede_bloquear', False):
                _actualizar_corazon_estado(request, {'puede_bloquear': False})
                colision_info['bloqueado'] = True
            else:
                nueva_vida = max(0, estado['vida'] - dano_total)
                _actualizar_corazon_estado(request, {'vida': nueva_vida})
                colision_info['bloqueado'] = False
                colision_info['vida_restante'] = nueva_vida
                # GAME OVER: si vida llegó a 0 -> setear bandera persistente
                if nueva_vida <= 0:
                    request.session['muffet_game_over'] = True
                    request.session.modified = True
                    return _draw_game_over(frame_w, frame_h)

    # Guardar info de colisión en sesión para que el frontend la lea
    if colision_ocurrio:
        request.session['muffet_last_collision'] = colision_info
    else:
        # Limpiar si no hubo colisión este frame
        request.session.pop('muffet_last_collision', None)

    # 8e. Guardar monstruos actualizados en sesión
    _save_monsters(request, monsters)

    # 9. Cargar imágenes de monstruos (araña.png, donut.png)
    araña_img, donut_img = _load_monster_images(request)

    # 10. Dibujar frame
    img = np.zeros((frame_h, frame_w, 3), dtype=np.uint8)
    purple = (200, 0, 200)

    # 3 líneas moradas (estáticas)
    for y_line in lane_y.values():
        cv2.line(img, (0, y_line), (frame_w, y_line), purple, 3)

    # Dibujar monstruos (debajo del corazón para que se vea encima al colisionar)
    _draw_monsters(img, monsters, araña_img, donut_img)

    # Dibujar corazón en su carril
    if 0 <= heart_x < frame_w - w_h and 0 <= heart_y < frame_h - h_h:
        img[heart_y:heart_y+h_h, heart_x:heart_x+w_h] = heart_img

    # Dibujar cupcake en el borde derecho
    ch, cw = cupcake_img.shape[:2]
    cupcake_x = frame_w - cw + 20
    cupcake_y = (frame_h - ch) // 2
    if cupcake_y < frame_h and cupcake_x < frame_w + cw:
        start_x = max(0, cupcake_x)
        end_x = min(frame_w, cupcake_x + cw)
        start_y = max(0, cupcake_y)
        end_y = min(frame_h, cupcake_y + ch)
        if start_x < end_x and start_y < end_y:
            src_x = start_x - cupcake_x
            src_y = start_y - cupcake_y
            img[start_y:end_y, start_x:end_x] = cupcake_img[src_y:src_y+end_y-start_y, src_x:src_x+end_x-start_x]

    request.session.modified = True
    ok, buffer = cv2.imencode(".jpg", img)

    # Header personalizado para indicar colisión (el frontend puede leerlo via fetch)
    response = HttpResponse(buffer.tobytes(), content_type="image/jpeg")
    if colision_ocurrio:
        response['X-Collision'] = '1'
        response['X-Collision-Dano'] = str(dano_total)
        response['X-Collision-Bloqueado'] = '1' if colision_info.get('bloqueado') else '0'
        # Info del primer monstruo que colisionó (para sonido)
        if eliminados:
            response['X-Collision-Type'] = eliminados[0]['type']  # 'araña' o 'donut'
    else:
        response['X-Collision'] = '0'
    return response


# --- ENDPOINT 11: Estado de colisión para frontend (polling ligero) ---
def muffet_colision_status(request):
    """Devuelve info de la última colisión y la limpia (para que suene una sola vez)."""
    colision = request.session.pop('muffet_last_collision', None)
    if colision:
        return JsonResponse({
            'colision': True,
            'dano': colision.get('dano', 0),
            'bloqueado': colision.get('bloqueado', False),
            'tipo': colision.get('eliminados', [{}])[0].get('type', 'araña') if colision.get('eliminados') else 'araña',
            'vida_restante': colision.get('vida_restante', 0),
        })
    return JsonResponse({'colision': False})