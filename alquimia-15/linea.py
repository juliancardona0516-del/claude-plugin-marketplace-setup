"""Calendario común a imagen y sonido."""
T = 12.0
V = 3600 / T                      # px/s del suelo del sendero
PASOS = 18                        # zancadas por ciclo
DUTY = .60                        # parte de la zancada con el pie en el suelo
FASE = dict(td=0., dd=.28, ti=.5, di=.78)      # trasera/delantera, derecha/izquierda (cercana/lejana)
PAJAROS = (6.0, 9.4)
TRONCOS = [(10.2, 130), (3.1, 96)]             # segundo en que cruza el centro, ancho
def sol(t):                       # 1 = sol a la vista, 0 = detrás de la cumbre
    s = lambda a, b, x: (lambda u: u * u * (3 - 2 * u))(min(max((x - a) / (b - a), 0.), 1.))
    return 1 - s(.5, 1.7, t) + s(3.5, 5.6, t)
