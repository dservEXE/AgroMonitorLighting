# -*- coding: utf-8 -*-
'''Генерация рисунков отчёта (report/figures/):
fig_3d_module.png, fig_architecture.png, fig_gui_mockup.png,
fig_synthetic_scene.png, fig_ramp.png (fig_control_series.png создаёт
demo_run.py по данным прогона).
'''

import pathlib
import sys

import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, FancyBboxPatch, Circle
import matplotlib.image as mpimg

_HERE = pathlib.Path(__file__).resolve()
if str(_HERE.parents[1]) not in sys.path:
    sys.path.insert(0, str(_HERE.parents[1]))

from agrolight.simulator import PigScene, FENCE_POSTS
from agrolight.transition import PROFILES, profile_value

ROOT = _HERE.parents[2]
FIG_DIR = ROOT / 'report' / 'figures'


def fig_3d_module():
    '''3D-схема: тросы, модуль с кольцевым светильником, конус камеры, пол.'''
    fig = plt.figure(figsize=(10, 7.2))
    ax = fig.add_subplot(111, projection='3d')
    # пол станка
    xs = np.linspace(0, 6.4, 40)
    ys = np.linspace(0, 4.8, 30)
    xx, yy = np.meshgrid(xs, ys)
    zz = np.zeros_like(xx)
    ax.plot_surface(xx, yy, zz, color='#c9c2b6', alpha=0.85, edgecolor='none')
    ax.plot_wireframe(xx[::6, ::6], yy[::6, ::6], zz[::6, ::6], color='#8f897e',
                      linewidth=0.3, alpha=0.6)
    # тросы от четырёх лебёдок к модулю
    module_top = (3.2, 2.4, 2.35)
    anchors = [(0.0, 0.0, 5.0), (6.4, 0.0, 5.0), (0.0, 4.8, 5.0), (6.4, 4.8, 5.0)]
    for ax0, ay0, az0 in anchors:
        ax.plot([ax0, module_top[0]], [ay0, module_top[1]], [az0, module_top[2]],
                color='#555555', linewidth=2.2, alpha=0.9)
        ax.scatter([ax0], [ay0], [az0], color='#333333', s=14)
    ax.text(0.3, -0.4, 5.0, 'лебёдки', fontsize=9, color='#333333')
    # корпус модуля (параллелепипед) в центре
    cx, cy = 3.2, 2.4
    hx, hy, hz = 0.42, 0.30, 0.35
    x0, y0, z0 = cx - hx, cy - hy, 2.0
    for dz in (0.0, hz):
        ax.plot([x0, x0 + 2 * hx, x0 + 2 * hx, x0, x0],
                [y0, y0, y0 + 2 * hy, y0 + 2 * hy, y0],
                [z0 + dz] * 5, color='#2c5f8a', linewidth=2.0)
    for px, py in ((x0, y0), (x0 + 2 * hx, y0), (x0, y0 + 2 * hy), (x0 + 2 * hx, y0 + 2 * hy)):
        ax.plot([px, px], [py, py], [z0, z0 + hz], color='#2c5f8a', linewidth=2.0)
    ax.text(cx, cy, z0 + hz + 0.35, 'сенсорный модуль', fontsize=10, color='#2c5f8a')
    # кольцевой светильник под модулем
    theta = np.linspace(0, 2 * np.pi, 80)
    ring_r = 0.17
    rx = cx + ring_r * np.cos(theta)
    ry = cy + ring_r * np.sin(theta)
    rz = np.full_like(theta, z0 - 0.03)
    ax.plot(rx, ry, rz, color='#e6a817', linewidth=5, alpha=0.95)
    ax.text(cx - 0.9, cy - 0.55, z0 - 0.03, 'кольцевой светильник', fontsize=9, color='#b07d00')
    # лучи света от кольца к полу (жёлтые, пунктир)
    for ang in np.linspace(0, 2 * np.pi, 12, endpoint=False):
        bx = cx + 1.15 * np.cos(ang)
        by = cy + 1.15 * np.sin(ang)
        ax.plot([cx + ring_r * np.cos(ang), bx], [cy + ring_r * np.sin(ang), by],
                [z0 - 0.03, 0.0], color='#f0c33c', linewidth=0.8, alpha=0.55, linestyle=':')
    # конус обзора камеры
    cam_z = z0 + hz + 0.04
    fov_x, fov_y = 1.7, 1.25
    corners = [(cx - fov_x, cy - fov_y), (cx + fov_x, cy - fov_y),
               (cx + fov_x, cy + fov_y), (cx - fov_x, cy + fov_y)]
    for fx, fy in corners:
        ax.plot([cx, fx], [cy, fy], [cam_z, 0.0], color='#7a3e8f', linewidth=1.2, alpha=0.8)
    ax.plot([corners[0][0], corners[1][0], corners[2][0], corners[3][0], corners[0][0]],
            [corners[0][1], corners[1][1], corners[2][1], corners[3][1], corners[0][1]],
            [0, 0, 0, 0, 0], color='#7a3e8f', linewidth=1.8)
    ax.text(cx + 0.15, cy, cam_z + 0.22, 'RGB-камера (OV5647)', fontsize=9, color='#7a3e8f')
    ax.text(cx + fov_x + 0.25, cy, 0.55, 'конус обзора', fontsize=9, color='#7a3e8f')
    # подписи осей и заголовок
    ax.set_xlabel('X, м')
    ax.set_ylabel('Y, м')
    ax.set_zlabel('Z, м')
    ax.set_title('Подвесной сенсорный модуль с кольцевым светильником (схема, не фото)', fontsize=11)
    ax.set_zlim(0, 5.2)
    ax.view_init(elev=24, azim=-62)
    fig.tight_layout()
    fig.savefig(FIG_DIR / 'fig_3d_module.png', dpi=150)
    plt.close(fig)


def box(ax, x, y, w, h, text, fc='#e8f0fa', ec='#2c5f8a', fs=8.5):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0.25',
                                 linewidth=1.2, edgecolor=ec, facecolor=fc))
    ax.text(x + w / 2, y + h / 2, text, ha='center', va='center', fontsize=fs, color='#152433')


def arrow(ax, x0, y0, x1, y1, color='#555555'):
    ax.annotate('', xy=(x1, y1), xytext=(x0, y0),
                arrowprops=dict(arrowstyle='-|>', color=color, lw=1.3))


def fig_architecture():
    '''Структурная схема модулей ПО.'''
    fig, ax = plt.subplots(figsize=(12.5, 7.6))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 64)
    ax.axis('off')
    box(ax, 2, 50, 22, 10, 'Оператор (ТЗ 4.1)\nрежим · интенсивность · пределы', fc='#fdeee0', ec='#c07a2c')
    box(ax, 2, 28, 15, 13, 'RGB-камера OV5647\nпоток RTSP\n(MediaMTX)', fc='#e8f0fa')
    box(ax, 21, 28, 15, 13, 'camera.py\nисточник кадров\nrtsp / каталог / видео', fc='#e8f0fa')
    box(ax, 40, 28, 16, 13, 'analyzer.py\nяркость Y50 · контраст\nпересвет f_sat · Qi', fc='#e8f0fa')
    box(ax, 60, 28, 16, 13, 'controller.py\nE = a + m·u\nгистерезис · EWMA', fc='#e8f0fa')
    box(ax, 80, 28, 16, 13, 'transition.py\nрампа\nквинтический smoothstep', fc='#e8f0fa')
    box(ax, 80, 6, 16, 13, 'light.py\nкоманда Modbus RTU\n0x06 · регистр 40001', fc='#e8f0fa')
    box(ax, 60, 6, 16, 13, 'Контроллер подсветки\nRS-485 (заглушка)\nUART / USB — альтернативы', fc='#f6f1e3', ec='#9a7b2f')
    box(ax, 40, 6, 16, 13, 'Кольцевой светильник\nосвещение сцены\nследующий RGB-кадр', fc='#f6f1e3', ec='#9a7b2f')
    box(ax, 2, 6, 16, 13, 'masks.py\nмаски YOLO11\n(файлы / подпроцесс\n/ синтетические)', fc='#e8f0fa')
    box(ax, 22, 6, 14, 13, 'logger.py\nжурнал CSV\n(ТЗ 4.2)', fc='#e8f0fa')
    arrow(ax, 17, 34.5, 21, 34.5)
    arrow(ax, 36, 34.5, 40, 34.5)
    arrow(ax, 56, 34.5, 60, 34.5)
    arrow(ax, 76, 34.5, 80, 34.5)
    arrow(ax, 88, 28, 88, 19.2)
    arrow(ax, 80, 12.5, 76.2, 12.5)
    arrow(ax, 60, 12.5, 56.2, 12.5)
    arrow(ax, 18, 12.5, 42, 26.5, color='#7a3e8f')
    ax.text(20, 20, 'маски -> анализ', fontsize=8, color='#7a3e8f')
    arrow(ax, 24, 50, 64, 41.5, color='#c07a2c')
    ax.text(30, 47, 'режим и пределы', fontsize=8, color='#c07a2c')
    arrow(ax, 58, 26.5, 31, 19.5, color='#2c7a4f')
    ax.text(36, 24.5, 'показатели и команды', fontsize=8, color='#2c7a4f')
    ax.text(2, 62, 'замкнутый контур: свет -> сцена -> кадр -> анализ -> команда -> свет',
            fontsize=9, color='#2c7a4f')
    ax.set_title('Структурная схема программного модуля адаптивного управления подсветкой', fontsize=11.5)
    fig.tight_layout()
    fig.savefig(FIG_DIR / 'fig_architecture.png', dpi=150)
    plt.close(fig)


def fig_gui_mockup():
    '''Макет интерфейса оператора (схематично, matplotlib).'''
    fig, ax = plt.subplots(figsize=(12, 7.4))
    ax.set_xlim(0, 12)
    ax.set_ylim(0, 7.6)
    ax.axis('off')
    ax.add_patch(Rectangle((0.1, 0.1), 11.8, 7.4, facecolor='#f4f6f8', edgecolor='#9aa7b4', linewidth=1.5))
    ax.add_patch(Rectangle((0.1, 6.6), 11.8, 0.9, facecolor='#2c5f8a', edgecolor='none'))
    ax.text(0.45, 7.05, 'АгроМонитор — управление подсветкой | v0.1.0-20261223',
            fontsize=11, color='white', va='center', fontweight='bold')
    # левая панель: режим и интенсивность
    ax.text(0.45, 6.3, 'Режим (ТЗ 4.1):', fontsize=10, fontweight='bold')
    ax.add_patch(Circle((0.75, 5.7), 0.11, facecolor='#2c5f8a', edgecolor='#2c5f8a'))
    ax.text(1.0, 5.7, 'Автоматический (выбран)', fontsize=10, va='center')
    ax.add_patch(Circle((0.75, 5.25), 0.11, facecolor='white', edgecolor='#9aa7b4'))
    ax.text(1.0, 5.25, 'Ручной', fontsize=10, va='center')
    ax.text(0.45, 4.6, 'Интенсивность (ручной режим): u = 0.50', fontsize=10, fontweight='bold')
    ax.plot([0.7, 6.4], [4.1, 4.1], color='#9aa7b4', linewidth=4, solid_capstyle='round')
    ax.plot([0.7, 0.7 + 5.7 * 0.55], [4.1, 4.1], color='#2c5f8a', linewidth=4, solid_capstyle='round')
    ax.add_patch(Circle((0.7 + 5.7 * 0.55, 4.1), 0.13, facecolor='#ffffff', edgecolor='#2c5f8a', linewidth=1.6))
    ax.text(0.7, 3.75, '0', fontsize=9, ha='center')
    ax.text(6.4, 3.75, '1', fontsize=9, ha='center')
    ax.text(0.45, 3.15, 'Пределы автоматического режима:', fontsize=10, fontweight='bold')
    ax.add_patch(Rectangle((0.45, 2.55), 1.9, 0.45, facecolor='white', edgecolor='#9aa7b4'))
    ax.text(0.6, 2.775, 'u_min = 0.00', fontsize=9, va='center')
    ax.add_patch(Rectangle((2.6, 2.55), 1.9, 0.45, facecolor='white', edgecolor='#9aa7b4'))
    ax.text(2.75, 2.775, 'u_max = 0.80', fontsize=9, va='center')
    ax.add_patch(FancyBboxPatch((0.45, 1.7), 1.9, 0.5, boxstyle='round,pad=0.1',
                                 facecolor='#2c7a4f', edgecolor='none'))
    ax.text(1.4, 1.95, 'Применить', fontsize=10, color='white', ha='center', va='center')
    ax.add_patch(FancyBboxPatch((2.6, 1.7), 1.9, 0.5, boxstyle='round,pad=0.1',
                                 facecolor='#b0413e', edgecolor='none'))
    ax.text(3.55, 1.95, 'Стоп', fontsize=10, color='white', ha='center', va='center')
    # правая панель: показатели
    ax.text(6.8, 6.3, 'Показатели кадра:', fontsize=10, fontweight='bold')
    metrics = [
        'Яркость Y50 кадра: 118 DN',
        'Контраст (Y90-Y10)/(Y90+Y10+1): 0.42',
        'Доля пересвета f_sat: 0.1 %',
        'Маски животных: 5 | в диапазоне: 5',
        'Качество Qi (среднее): 0.81 | статус: ok_all',
    ]
    for i, line in enumerate(metrics):
        ax.text(6.8, 5.8 - 0.38 * i, line, fontsize=9.5, va='center')
    ax.text(6.8, 3.55, 'Журнал (CSV, ТЗ 4.2):', fontsize=10, fontweight='bold')
    rows = [
        '2026-12-23T10:00:01;auto;frame_002;0.55;0.54;118.2;0.42;0.001;5;5;0.79;0.81;ok_all;...',
        '2026-12-23T10:00:02;auto;frame_003;0.55;0.55;119.0;0.42;0.001;5;5;0.79;0.81;ok_all;...',
        '2026-12-23T10:00:03;auto;frame_004;0.55;0.55;117.8;0.42;0.001;5;5;0.78;0.80;ok_all;...',
    ]
    for i, line in enumerate(rows):
        ax.add_patch(Rectangle((6.8, 2.9 - 0.42 * i), 4.85, 0.38, facecolor='white', edgecolor='#c3ccd5'))
        ax.text(6.9, 3.09 - 0.42 * i, line, fontsize=6.6, va='center', color='#33475b')
    ax.set_title('Макет интерфейса оператора (схематичная иллюстрация, не реализованный GUI)', fontsize=11.5)
    fig.tight_layout()
    fig.savefig(FIG_DIR / 'fig_gui_mockup.png', dpi=150)
    plt.close(fig)


def fig_synthetic_scene():
    '''Синтетический кадр сцены с масками и подписями, 2 условия.'''
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 5.6))
    cases = [('weak_uniform', 0.5, 'Слабое равномерное: фон 20 лк, u = 0.50'),
             ('nonuniform', 0.7, 'Неравномерное: пятно у окна 150 лк, тень 5 лк, u = 0.70')]
    for ax, (scenario, u_val, title) in zip(axes, cases):
        scene = PigScene(scenario, seed=20261223)
        frame = scene.render(u_val)
        ax.imshow(frame)
        colors = ['#ff4d4d', '#ffa64d', '#ffe14d', '#4dff88', '#4dc3ff']
        for m, color in zip(scene.gt_masks, colors):
            poly = np.array(m['polygon'])
            ax.plot(np.append(poly[:, 0], poly[0, 0]), np.append(poly[:, 1], poly[0, 1]),
                    color=color, linewidth=1.6, alpha=0.95)
            ax.text(poly[:, 0].mean(), poly[:, 1].mean() - 6, m['id'].replace('pig_', 'свинья '),
                    fontsize=7.5, color=color, ha='center', fontweight='bold')
        ax.annotate('окно (боковой свет)', xy=(14, 122), xytext=(26, 40),
                    fontsize=8, color='white', arrowprops=dict(arrowstyle='->', color='white', lw=1))
        ax.annotate('ограждение (металл, блики)', xy=(300, 52), xytext=(255, 96),
                    fontsize=8, color='white', arrowprops=dict(arrowstyle='->', color='white', lw=1))
        if scenario == 'nonuniform':
            ax.annotate('яркое пятно ~150 лк', xy=(150, 140), xytext=(330, 235),
                        fontsize=8, color='white', arrowprops=dict(arrowstyle='->', color='white', lw=1))
            ax.annotate('тень ~5 лк', xy=(560, 330), xytext=(470, 415),
                        fontsize=8, color='white', arrowprops=dict(arrowstyle='->', color='white', lw=1))
        ax.set_title(title, fontsize=10)
        ax.set_xticks([])
        ax.set_yticks([])
    fig.suptitle('Синтетическая иллюстрация сцены стенда (имитация, не реальные кадры): эталонные маски животных', fontsize=11)
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(FIG_DIR / 'fig_synthetic_scene.png', dpi=150)
    plt.close(fig)


def fig_ramp():
    '''Профили плавного включения u(t) и их производные (блок 9).'''
    t_ramp = 2.0
    dt = 0.01
    t = np.arange(0, t_ramp + dt, dt)
    styles = {'linear': ('#1f77b4', '-'), 'exponential': ('#d62728', '--'),
              'cosine': ('#2ca02c', '-.'), 'cubic': ('#ff7f0e', ':'),
              'quintic': ('#9467bd', '-')}
    names = {'linear': 'линейная', 'exponential': 'экспоненциальная (τ=T/5)',
             'cosine': 'косинусная', 'cubic': 'кубический smoothstep',
             'quintic': 'квинтический smoothstep (по умолчанию)'}
    fig, axes = plt.subplots(1, 2, figsize=(12, 5.2))
    for name in PROFILES:
        u = np.array([profile_value(name, s) for s in t / t_ramp])
        du = np.gradient(u, dt)
        color, ls = styles[name]
        lw = 2.6 if name == 'quintic' else 1.8
        axes[0].plot(t, u, color=color, linestyle=ls, linewidth=lw, label=names[name])
        axes[1].plot(t, du, color=color, linestyle=ls, linewidth=lw, label=names[name])
    axes[0].set_xlabel('t, с')
    axes[0].set_ylabel('u, отн. ед.')
    axes[0].set_title('Профили плавного включения u(t), T = 2 с')
    axes[0].grid(True, alpha=0.3)
    axes[1].set_xlabel('t, с')
    axes[1].set_ylabel("u'(t), 1/с")
    axes[1].set_title('Скорость изменения интенсивности u\'(t)')
    axes[1].grid(True, alpha=0.3)
    axes[0].legend(fontsize=7.5, loc='lower right')
    axes[1].legend(fontsize=7.5, loc='upper left')
    fig.suptitle('Функции плавного перехода интенсивности (блок 9): пиковые скорости при T = 2 с: линейная 0.50, квинтическая 0.94, экспоненциальная 2.52 (1/с)', fontsize=10)
    fig.tight_layout(rect=[0, 0, 1, 0.93])
    fig.savefig(FIG_DIR / 'fig_ramp.png', dpi=150)
    plt.close(fig)


def main():
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    print('Генерация рисунков отчёта в %s' % FIG_DIR)
    fig_3d_module()
    print('  fig_3d_module.png')
    fig_architecture()
    print('  fig_architecture.png')
    fig_gui_mockup()
    print('  fig_gui_mockup.png')
    fig_synthetic_scene()
    print('  fig_synthetic_scene.png')
    fig_ramp()
    print('  fig_ramp.png')
    print('Готово. fig_control_series.png создаёт demo_run.py')
    return 0


if __name__ == '__main__':
    sys.exit(main())