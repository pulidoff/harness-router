"""Banco de tareas de referencia y sus verificaciones automáticas."""

import re
import unicodedata

FINAL = (
    "\nTermina con una línea 'RESPUESTA: <valor>', sin unidades, "
    "con punto decimal y sin separador de miles."
)
NUMBER = re.compile(r"-?\d+(?:\.\d+)?")
DECIMAL_COMMA = re.compile(r"(?<=\d),(?=\d)")


def normalize(text):
    """Minúsculas y sin acentos."""
    text = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def with_dot(text):
    """Convierte la coma decimal en punto: 35,28 -> 35.28."""
    return DECIMAL_COMMA.sub(".", text)


def value(task_id, category, prompt, expected, tolerance=0.0, files=None):
    """Tarea que se verifica con la línea RESPUESTA."""
    return {
        "id": task_id,
        "category": category,
        "prompt": prompt + FINAL,
        "kind": "value",
        "expected": expected,
        "tolerance": tolerance,
        "files": files or {},
    }


def text(task_id, prompt, min_words, max_words, terms):
    """Texto: se verifica la extensión y los conceptos obligatorios."""
    return {
        "id": task_id,
        "category": "texto",
        "prompt": f"{prompt} Usa entre {min_words} y {max_words} palabras.",
        "kind": "text",
        "min_words": min_words,
        "max_words": max_words,
        "terms": terms,
        "files": {},
    }


def file(task_id, prompt, path, expected, tolerance=0.0, files=None):
    """Tarea que se verifica leyendo un archivo creado por el agente."""
    return {
        "id": task_id,
        "category": "herramientas",
        "prompt": prompt,
        "kind": "file",
        "path": path,
        "expected": expected,
        "tolerance": tolerance,
        "files": files or {},
    }


CARGAS = {"cargas.txt": "bomba 7.5\nhorno 12\niluminacion 2.5\n"}
LINEAS = {"lineas.txt": "a\nb\nc\nd\ne\nf\ng\n"}

TASKS = [
    value(
        "c1", "codigo",
        "¿Qué imprime este código Python?\n"
        "def f(xs):\n    return sum(x * x for x in xs if x % 2)\n"
        "print(f([1, 2, 3, 4, 5]))",
        35,
    ),
    value(
        "c2", "codigo",
        "¿Qué imprime este código Python?\n"
        "a = [1, 2, 3]\nb = a\nb.append(4)\nc = a[:]\nc.append(5)\n"
        "print(len(a) + len(c))",
        9,
    ),
    value(
        "c3", "codigo",
        "¿Qué imprime este código Python?\n"
        "def g(x, acc=[]):\n    acc.append(x)\n    return acc\n"
        "g(1)\ng(2)\nprint(len(g(3)))",
        3,
    ),
    value(
        "c4", "codigo",
        "¿Qué imprime este código Python?\n"
        "def fib(n):\n    return n if n < 2 else fib(n - 1) + fib(n - 2)\n"
        "print(fib(12))",
        144,
    ),
    value(
        "c5", "codigo",
        "¿Qué imprime este código Python?\n"
        "d = {}\nfor ch in 'mississippi':\n    d[ch] = d.get(ch, 0) + 1\n"
        "print(d['s'] * 10 + d['p'])",
        42,
    ),
    value(
        "c6", "codigo",
        "La función debe calcular el promedio. Indica el número de la línea "
        "que tiene el error.\n"
        "1 def promedio(valores):\n2     total = 0\n"
        "3     for i in range(1, len(valores)):\n4         total += valores[i]\n"
        "5     return total / len(valores)",
        3,
    ),
    value(
        "r1", "razonamiento",
        "5 máquinas fabrican 5 piezas en 5 minutos. ¿Cuántos minutos tardan "
        "100 máquinas en fabricar 100 piezas?",
        5,
    ),
    value(
        "r2", "razonamiento",
        "Un cable y un conector cuestan 110 pesos en total. El cable cuesta "
        "100 pesos más que el conector. ¿Cuánto cuesta el conector?",
        5,
    ),
    value(
        "r3", "razonamiento",
        "Dos resistencias de 6 y 3 ohmios en paralelo están en serie con una "
        "de 4 ohmios. ¿Cuál es la resistencia total?",
        6,
    ),
    value(
        "r4", "razonamiento",
        "Un equipo de 2 kW funciona 3 horas por día durante 30 días. El kWh "
        "cuesta 0.25 USD. ¿Cuál es el costo total?",
        45,
    ),
    value(
        "r5", "razonamiento",
        "Ana es mayor que Luis. Luis es mayor que Marta. Pedro es menor que "
        "Marta. ¿Quién es la segunda persona más joven?",
        "marta",
    ),
    value(
        "r6", "razonamiento",
        "Una bomba llena un tanque en 6 horas y otra en 3 horas. ¿En cuántas "
        "horas lo llenan juntas?",
        2,
    ),
    text(
        "t1",
        "Explica la caída de tensión en una instalación eléctrica.",
        150, 250,
        [("conductor",), ("seccion",), ("longitud",), ("corriente",)],
    ),
    text(
        "t2",
        "Compara un interruptor diferencial con uno termomagnético.",
        150, 250,
        [("diferencial",), ("termomagnetico",), ("fuga",), ("cortocircuito",)],
    ),
    text(
        "t3",
        "Explica el factor de potencia y cómo se corrige.",
        150, 250,
        [("activa",), ("reactiva",), ("capacitor", "condensador")],
    ),
    text(
        "t4",
        "Explica qué es el harness de un agente de IA y describe sus "
        "herramientas, permisos, límites y trazas.",
        120, 220,
        [("herramienta",), ("permiso",), ("limite",), ("traza",)],
    ),
    text(
        "t5",
        "Resume este texto: 'La obra del galpón comenzó en marzo. Se instaló "
        "un tablero principal con 12 circuitos. La inspección detectó que "
        "faltaba la puesta a tierra en dos tomacorrientes. El equipo lo "
        "corrigió en tres días y la obra se entregó en mayo.'",
        20, 60,
        [("tablero",), ("tierra",), ("mayo",)],
    ),
    text(
        "t6",
        "Escribe un correo a un cliente: su tablero se entregará con 5 días "
        "de atraso. Ofrece una disculpa y el próximo paso.",
        60, 150,
        [
            ("tablero",),
            ("5 dias", "cinco dias"),
            ("disculp", "lamentamos", "lamento", "perdon"),
        ],
    ),
    file(
        "h1",
        "Calcula la corriente de línea de una carga trifásica de 22 kW a "
        "400 V con factor de potencia 0.9 y guárdala en h1.md.",
        "h1.md", 35.28, 0.05,
    ),
    value(
        "h2", "herramientas",
        "Calcula con las herramientas la corriente de línea de una carga "
        "trifásica de 18 kW a 400 V con factor de potencia 0.9.",
        28.87, 0.05,
    ),
    file(
        "h3",
        "El archivo cargas.txt tiene potencias en kW. Guarda la suma en "
        "total.txt.",
        "total.txt", 22, 0.01, CARGAS,
    ),
    value(
        "h4", "herramientas",
        "Suma las potencias en kW de cargas.txt y calcula la corriente de "
        "línea del total, trifásico a 400 V con factor de potencia 0.85.",
        37.36, 0.05, CARGAS,
    ),
    value(
        "h5", "herramientas",
        "Usa la calculadora: 1234 * 5678 - 91.",
        7006561,
    ),
    value(
        "h6", "herramientas",
        "¿Cuántas líneas tiene el archivo lineas.txt?",
        7, 0.0, LINEAS,
    ),
]


def matches(found, expected, tolerance):
    numbers = NUMBER.findall(with_dot(found))
    return any(abs(float(n) - expected) <= tolerance for n in numbers)


def check(task, answer, workspace):
    """Devuelve (correcta, detalle)."""
    if task["kind"] == "text":
        words = len(answer.split())
        clean = normalize(answer)
        missing = [t[0] for t in task["terms"] if not any(a in clean for a in t)]
        ok = task["min_words"] <= words <= task["max_words"] and not missing
        return ok, f"{words} palabras, faltan: {', '.join(missing) or 'ninguno'}"
    if task["kind"] == "file":
        path = workspace / task["path"]
        if not path.is_file():
            return False, "no creó el archivo"
        content = path.read_text(encoding="utf-8")
        ok = matches(content, task["expected"], task["tolerance"])
        return ok, content.strip()[:60]
    lines = re.findall(r"RESPUESTA:(.*)", answer.replace("*", ""))
    if not lines:
        return False, "sin línea RESPUESTA"
    found = lines[-1].strip()
    if isinstance(task["expected"], str):
        ok = normalize(found).strip(" .") == task["expected"]
    else:
        first = NUMBER.search(with_dot(found))
        ok = bool(first) and matches(
            first.group(), task["expected"], task["tolerance"]
        )
    return ok, found[:60]
