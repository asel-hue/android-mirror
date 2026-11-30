# -*- coding: utf-8 -*-
"""Options avancées de scrcpy 5 (mixin de ScrcpyGUI) : cartes repliables de l'onglet
Configuration, listes lues sur l'appareil (applications, écrans, caméras, encodeurs),
application dans sa fenêtre et mode OTG.

Construction de la commande : scrcpy_cmd.py ; analyse des listes : device_lists.py.
Chaque contrôle est grisé (avec la raison dans son infobulle) quand l'option n'existe pas
dans le scrcpy installé (`scrcpy --help`), quand la version d'Android ne la permet pas
(capabilities.feature_gates) ou quand un autre réglage la rend sans effet (source caméra,
lecture seule, sans audio…).

Options de scrcpy volontairement non exposées :
- ``--pause-on-exit`` : garde la console ouverte à la fermeture ; l'application n'a pas de
  console (sortie relayée dans le journal), l'option bloquerait seulement scrcpy.
- ``--tcpip`` : l'application gère déjà le Wi-Fi (``adb tcpip`` + ``adb connect``, profils,
  reconnexion automatique) ; ``--tcpip`` ferait la même chose dans scrcpy, hors de la liste
  des appareils et des profils.
- ``--orientation`` : raccourci de ``--display-orientation`` + ``--record-orientation``,
  proposés séparément.
- ``--otg`` n'est pas un réglage enregistré : c'est un lancement dédié (fenêtre séparée).
"""

import os
import re
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import ttk, messagebox, colorchooser

from . import capabilities, device_lists, scrcpy_cmd
from .theme import ICONS, Tooltip

# Analyse de chaque liste
_PARSERS = {'apps': device_lists.parse_list_apps,
            'displays': device_lists.parse_list_displays,
            'cameras': device_lists.parse_list_cameras,
            'camera_sizes': device_lists.parse_list_camera_sizes,
            'encoders': device_lists.parse_list_encoders}
_LIST_LABELS = {'apps': "applications", 'displays': "écrans", 'cameras': "caméras",
                'camera_sizes': "tailles de capture", 'encoders': "encodeurs"}
LIST_TIMEOUT = 90       # --list-apps lit le nom de chaque application : quelques secondes
APP_LIST_LIMIT = 300    # éléments affichés dans la liste déroulante des applications

OTG_WARNING = (
    "Le mode OTG simule un clavier et une souris USB branchés au téléphone : il fonctionne "
    "SANS le débogage USB, mais n’affiche PAS l’écran (ni le son).\n\n"
    "• USB uniquement (pas de Wi-Fi).\n"
    "• Sous Windows, il faut un pilote USB WinUSB pour le téléphone (outil Zadig) ; "
    "sinon scrcpy indique « Could not open USB device ».\n"
    "• scrcpy arrête le serveur ADB : le miroir en cours est coupé et la liste des "
    "appareils est en pause jusqu’à la fermeture de la fenêtre OTG.\n\n"
    "Lancer le mode OTG ?")


def _leading_int(text):
    """« 2 (1920x1080) » -> « 2 » (identifiant d'écran) ; texte sans nombre -> ''."""
    m = re.match(r'\s*(\d+)', text or '')
    return m.group(1) if m else ''


class AdvancedMixin:
    # --- État ---

    def _init_advanced(self):
        self._adv_gated = []        # [(widget, Tooltip, état actif, [vérifications], texte)]
        self._list_cache = {}       # (clé appareil, type) -> liste analysée
        self._list_busy = set()
        self._card_badges = []      # [(badge, clés, header)]
        self.otg_process = None
        self._apps = []             # applications de l'appareil sélectionné

    # --- Cartes repliables ---

    def create_collapsible_card(self, parent, title, summary=None, keys=()):
        """Carte fermée par défaut : chevron + titre + résumé ; badge « N réglages » quand
        des réglages de la carte (`keys`) diffèrent de leur valeur par défaut."""
        px = self.px
        card = ttk.Frame(parent, style='Card.TFrame', padding=(px(12), px(8), px(16), px(8)))
        card.pack(fill=tk.X, pady=(0, px(8)))
        header = ttk.Frame(card, style='CardBody.TFrame')
        header.pack(fill=tk.X)
        chevron = ttk.Button(header, text=ICONS['chevron_right'], style='Icon.TButton')
        chevron.pack(side=tk.LEFT)
        title_lbl = ttk.Label(header, text=title, style='Card.Section.TLabel', cursor='hand2')
        title_lbl.pack(side=tk.LEFT, padx=(px(4), 0))
        badge = ttk.Label(header, text="", style='Card.Badge.TLabel')
        widgets = [header, title_lbl]
        if summary:
            sub = ttk.Label(header, text=summary, style='Card.Muted.TLabel', cursor='hand2')
            sub.pack(side=tk.LEFT, padx=(px(12), 0))
            widgets.append(sub)
        body = ttk.Frame(card, style='CardBody.TFrame')
        state = {'open': False}

        def toggle(_event=None):
            state['open'] = not state['open']
            if state['open']:
                body.pack(fill=tk.X, pady=(px(10), px(4)))
                chevron.configure(text=ICONS['chevron_down'])
            else:
                body.pack_forget()
                chevron.configure(text=ICONS['chevron_right'])

        chevron.configure(command=toggle)
        for w in widgets:
            w.bind('<Button-1>', toggle)
        Tooltip(chevron, "Afficher / masquer")
        body.header, body.card, body.toggle = header, card, toggle
        body.is_open = lambda: state['open']
        if keys:
            self._card_badges.append((badge, tuple(keys)))
            for key in keys:
                self.config[key].trace_add('write', lambda *a: self._refresh_card_badges())
        return body

    def _refresh_card_badges(self):
        from .config import ADVANCED_DEFAULTS
        for badge, keys in getattr(self, '_card_badges', []):
            count = 0
            for key in keys:
                try:
                    value = self.config[key].get()
                except tk.TclError:
                    continue
                if value != ADVANCED_DEFAULTS.get(key, value):
                    count += 1
            try:
                if count:
                    badge.configure(text=f"{count} réglage{'s' if count > 1 else ''}")
                    badge.pack(side=tk.RIGHT)
                else:
                    badge.pack_forget()
            except tk.TclError:
                pass

    # --- Contrôles grisés selon scrcpy / Android / autres réglages ---

    def _gate(self, widget, text, checks, active='normal'):
        """Enregistre un contrôle : infobulle `text`, grisé si une vérification échoue."""
        tip = Tooltip(widget, text)
        self._adv_gated.append((widget, tip, active, list(checks), text))
        return widget

    def _opt_check(self, option):
        """Vérification : l'option existe dans le scrcpy installé."""
        def check():
            supported = getattr(self, 'supported_options', None)
            if supported is None or option in supported:
                return None
            return (f"Non prise en charge par scrcpy {self.current_version} "
                    f"(--{option}) : mettez scrcpy à jour (onglet Diagnostic)")
        return check

    def _gate_check(self, gate):
        """Vérification : version d'Android / matériel (capabilities.feature_gates)."""
        def check():
            ok, reason = capabilities.feature_gates(self.current_caps())[gate]
            return None if ok else f"{reason} (appareil sélectionné)"
        return check

    def _setting_check(self, key, expected, reason):
        def check():
            return None if self.config[key].get() == expected else reason
        return check

    def _camera_check(self):
        return self._setting_check('video_source', 'camera',
                                   "Choisissez la source vidéo « Caméra »")

    def _display_check(self):
        return self._setting_check('video_source', 'display',
                                   "Sans effet avec la source caméra")

    def _control_check(self):
        return self._setting_check('no_control', False,
                                   "Sans effet en lecture seule (aucun contrôle)")

    def _audio_check(self):
        return self._setting_check('no_audio', False,
                                   "« Sans audio » est coché (Affichage et qualité)")

    def _update_advanced_widgets(self):
        for widget, tip, active, checks, text in getattr(self, '_adv_gated', []):
            reason = None
            for check in checks:
                reason = check()
                if reason:
                    break
            try:
                widget.configure(state=active if reason is None else 'disabled')
            except tk.TclError:
                pass
            tip.text = text if reason is None else f"{text}\nIndisponible : {reason}"
        self._refresh_card_badges()

    # --- Petits constructeurs ---

    def _adv_check(self, parent, key, label, text, checks=(), row=None):
        cb = ttk.Checkbutton(parent, text=label, variable=self.config[key])
        if row is None:
            cb.pack(anchor='w')
        else:
            cb.grid(row=row, column=0, columnspan=3, sticky='w')
        return self._gate(cb, text, checks)

    def _list_button(self, parent, tip, command):
        btn = ttk.Button(parent, text=ICONS['refresh'], style='Icon.TButton', command=command)
        self._gate(btn, tip, [self._device_ready_check])
        return btn

    def _device_ready_check(self):
        if self._otg_active():
            return "Mode OTG en cours (ADB en pause)"
        return None if self.get_selected_serial() else "Aucun appareil prêt"

    def _field_with_button(self, grid, widget_factory, tip, command):
        frame = ttk.Frame(grid, style='CardBody.TFrame')
        widget = widget_factory(frame)
        widget.pack(side=tk.LEFT)
        btn = self._list_button(frame, tip, command)
        btn.pack(side=tk.LEFT, padx=(self.px(4), 0))
        return frame, widget

    # --- Construction des cartes ---

    def create_advanced_cards(self, parent):
        px = self.px
        ttk.Label(parent, text="Options avancées", style='Strong.TLabel').pack(
            anchor='w', pady=(px(4), px(2)))
        ttk.Label(parent, text="Réglages de scrcpy pour des besoins particuliers. Ils sont "
                               "propres au téléphone sélectionné, sauf le décodage vidéo et "
                               "la fenêtre (PC).",
                  style='Muted.TLabel', wraplength=px(640), justify='left').pack(
            anchor='w', pady=(0, px(8)))
        self._create_video_card(parent)
        self._create_camera_card(parent)
        self._create_screen_card(parent)
        self._create_audio_card(parent)
        self._create_gamepad_card(parent)
        self._create_power_card(parent)
        self._create_troubleshoot_card(parent)
        self._sync_camera_zoom_scale()
        self._update_advanced_widgets()

    def _create_video_card(self, parent):
        body = self.create_collapsible_card(
            parent, "Vidéo avancée", "décodage, codec, encodeur",
            keys=('hwdec', 'video_codec', 'video_encoder'))
        grid = self._form_grid(body)
        hwdec = self._make_choice(grid, 'hwdec', self.HWDEC_MODES, 34)
        self._form_row(grid, 0, "Décodage vidéo (PC)", hwdec)
        self._gate(hwdec, "Automatique : la carte graphique du PC décode la vidéo (moins de "
                          "charge).\nProcesseur : à essayer si l’image est noire, verte, "
                          "saccadée ou si scrcpy plante au démarrage.",
                   [self._opt_check('hwdec')], active='readonly')
        codec = self._make_choice(grid, 'video_codec', self.VIDEO_CODECS, 34)
        self._form_row(grid, 1, "Codec vidéo", codec)
        self._gate(codec, "Format de compression de la vidéo envoyée par le téléphone.\n"
                          "H.265 et AV1 donnent une meilleure image au même débit, si le "
                          "téléphone a l’encodeur (bouton ↻ de « Encodeur »).",
                   [self._opt_check('video-codec')], active='readonly')
        frame, self.video_encoder_combo = self._field_with_button(
            grid, lambda f: self._make_value_combo(f, 'video_encoder', [], "Automatique", 34),
            "Lister les encodeurs du téléphone (scrcpy --list-encoders, lecture seule)",
            lambda: self.load_device_list('encoders', self._on_encoders_loaded, force=True))
        self._form_row(grid, 2, "Encodeur vidéo", frame, last=True)
        self._gate(self.video_encoder_combo,
                   "Encodeur précis du téléphone pour le codec choisi (vide = automatique). "
                   "« hw » = matériel (rapide), « sw » = logiciel.",
                   [self._opt_check('video-encoder')])
        self.config['video_codec'].trace_add('write', lambda *a: self._fill_encoder_combo())
        self.video_encoder_info = self._muted(
            body, "Si l’image ne s’affiche pas après un changement de codec, revenez à H.264 "
                  "et à l’encodeur automatique.", pady=(self.px(8), 0))

    def _create_camera_card(self, parent):
        px = self.px
        body = self.create_collapsible_card(
            parent, "Caméra", "lampe, zoom, taille, images/s",
            keys=('camera_torch', 'camera_zoom', 'camera_size', 'camera_fps',
                  'camera_high_speed'))
        cam = [self._camera_check(), self._gate_check('camera')]
        self._adv_check(body, 'camera_torch', "Allumer la lampe au démarrage",
                        "Allume le flash de la caméra au lancement du miroir (--camera-torch).\n"
                        "Pendant le miroir : bouton Lampe des Commandes (onglet Écran).",
                        cam + [self._opt_check('camera-torch')])
        grid = self._form_grid(body, pady_top=px(8))
        zoom_frame = ttk.Frame(grid, style='CardBody.TFrame')
        self.camera_zoom_scale = ttk.Scale(zoom_frame, from_=1.0, to=10.0, orient='horizontal',
                                           length=px(220), command=self._on_zoom_scale)
        self.camera_zoom_scale.pack(side=tk.LEFT)
        self.camera_zoom_label = ttk.Label(zoom_frame, text="", style='Card.TLabel', width=9)
        self.camera_zoom_label.pack(side=tk.LEFT, padx=(px(8), 0))
        reset = ttk.Button(zoom_frame, text="Réinitialiser", style='Ghost.TButton',
                           command=lambda: self.config['camera_zoom'].set(''))
        reset.pack(side=tk.LEFT, padx=(px(4), 0))
        self._form_row(grid, 0, "Zoom initial", zoom_frame)
        zoom_tip = ("Zoom de la caméra au démarrage (--camera-zoom).\nPendant le miroir : "
                    "boutons Zoom +/− des Commandes (onglet Écran).")
        self._gate(self.camera_zoom_scale, zoom_tip, cam + [self._opt_check('camera-zoom')])
        self._gate(reset, zoom_tip, cam + [self._opt_check('camera-zoom')])
        self.config['camera_zoom'].trace_add('write', lambda *a: self._sync_camera_zoom_scale())

        frame, self.camera_size_combo = self._field_with_button(
            grid, lambda f: self._make_value_combo(f, 'camera_size', [], "Automatique", 16),
            "Lister les caméras et leurs tailles (scrcpy --list-cameras / --list-camera-sizes, "
            "lecture seule)", self.load_camera_lists)
        self._form_row(grid, 1, "Taille de capture", frame)
        self._gate(self.camera_size_combo,
                   "Résolution exacte de la caméra, ex. 1920x1080 (--camera-size).\n"
                   "Remplace « Résolution max. » en mode caméra.",
                   cam + [self._opt_check('camera-size')])
        fps = self._make_value_combo(grid, 'camera_fps', ['15', '24', '30', '60', '120', '240'],
                                     "Par défaut (30)", 16)
        self._form_row(grid, 2, "Images/s de la caméra", fps, last=True)
        self._gate(fps, "Cadence de la caméra (--camera-fps). 60 et plus : selon le téléphone "
                        "(voir la liste ↻).", cam + [self._opt_check('camera-fps')])
        self._adv_check(body, 'camera_high_speed', "Mode haute vitesse (ralenti)",
                        "Capture haute vitesse (--camera-high-speed) : nécessite un nombre "
                        "d’images/s (ex. 120) et une taille compatible (liste ↻).",
                        cam + [self._opt_check('camera-high-speed')]).pack_configure(
            pady=(px(8), 0))
        self.camera_info = self._muted(
            body, "Réglages utilisés avec la source « Caméra » (Source vidéo et audio). Le "
                  "bouton ↻ liste les caméras du téléphone et leurs tailles.", pady=(px(8), 0))

    def _create_screen_card(self, parent):
        px = self.px
        body = self.create_collapsible_card(
            parent, "Écran et orientation", "écran affiché, recadrage, rotation, fenêtre",
            keys=('display_id', 'crop', 'capture_orientation', 'display_orientation',
                  'record_orientation', 'window_borderless', 'render_fit',
                  'no_window_aspect_ratio_lock', 'background_color'))
        disp = [self._display_check()]
        grid = self._form_grid(body)
        frame, self.display_id_combo = self._field_with_button(
            grid, lambda f: self._make_value_combo(
                f, 'display_id', [], "Principal", 22,
                parse=_leading_int),
            "Lister les écrans du téléphone (scrcpy --list-displays, lecture seule)",
            lambda: self.load_device_list('displays', self._on_displays_loaded, force=True))
        self._form_row(grid, 0, "Écran à afficher", frame)
        self._gate(self.display_id_combo,
                   "Écran du téléphone à afficher (--display-id) : écran externe, écran "
                   "secondaire d’un pliable… Sans effet avec un écran virtuel.",
                   disp + [self._opt_check('display-id'),
                           self._setting_check('new_display', False,
                                               "Un écran virtuel est créé (Écran virtuel et "
                                               "application)")])
        crop = ttk.Entry(grid, textvariable=self.config['crop'], width=22)
        self._form_row(grid, 1, "Recadrage (l:h:x:y)", crop)
        self._gate(crop, "Affiche seulement une zone de l’écran : largeur:hauteur:x:y en "
                         "pixels, dans l’orientation naturelle (ex. 1080:1200:0:600 = moitié "
                         "basse d’un écran 1080x2400). Vide = écran entier.",
                   disp + [self._opt_check('crop')])
        rows = [('capture_orientation', "Orientation capturée", self.CAPTURE_ORIENTATIONS,
                 'capture-orientation',
                 "Orientation de la vidéo capturée sur le téléphone. « Verrouiller » garde "
                 "la même orientation même si le téléphone pivote."),
                ('display_orientation', "Affichage sur le PC", self.DISPLAY_ORIENTATIONS,
                 'display-orientation',
                 "Pivote ou retourne seulement l’image affichée sur le PC (le téléphone et "
                 "l’enregistrement ne changent pas)."),
                ('record_orientation', "Orientation de l’enregistrement",
                 self.RECORD_ORIENTATIONS, 'record-orientation',
                 "Rotation enregistrée dans le fichier vidéo (lecteurs compatibles).")]
        for i, (key, label, choices, opt, tip) in enumerate(rows, start=2):
            combo = self._make_choice(grid, key, choices, 34)
            self._form_row(grid, i, label, combo, last=i == 4)
            self._gate(combo, tip, [self._opt_check(opt)], active='readonly')

        ttk.Label(body, text="Fenêtre scrcpy (PC)", style='Card.Strong.TLabel').pack(
            anchor='w', pady=(px(12), px(4)))
        sep_only = "Fenêtre séparée seulement (le miroir intégré gère sa propre fenêtre)."
        self._adv_check(body, 'window_borderless', "Sans bordure ni barre de titre",
                        f"Fenêtre sans décorations (--window-borderless). {sep_only}",
                        [self._opt_check('window-borderless')])
        self._adv_check(body, 'no_window_aspect_ratio_lock', "Proportions libres",
                        "La fenêtre peut être redimensionnée sans garder les proportions de "
                        f"l’écran (--no-window-aspect-ratio-lock). {sep_only}",
                        [self._opt_check('no-window-aspect-ratio-lock')])
        wgrid = self._form_grid(body, pady_top=px(8))
        fit = self._make_choice(wgrid, 'render_fit', self.RENDER_FITS, 34)
        self._form_row(wgrid, 0, "Ajustement de l’image", fit)
        self._gate(fit, "Comment l’image remplit la fenêtre (--render-fit). Automatique : "
                        "adapter avec bandes noires (taille réelle pour un écran virtuel "
                        "redimensionnable).", [self._opt_check('render-fit')], active='readonly')
        color_frame = ttk.Frame(wgrid, style='CardBody.TFrame')
        color_entry = ttk.Entry(color_frame, textvariable=self.config['background_color'], width=10)
        color_entry.pack(side=tk.LEFT)
        pick = ttk.Button(color_frame, text="Choisir…", style='Ghost.TButton',
                          command=self._pick_background_color)
        pick.pack(side=tk.LEFT, padx=(px(8), 0))
        self._form_row(wgrid, 1, "Couleur des bandes", color_frame, last=True)
        color_tip = ("Couleur autour de l’image (--background-color), ex. #202020. "
                     "Vide = gris foncé de scrcpy.")
        self._gate(color_entry, color_tip, [self._opt_check('background-color')])
        self._gate(pick, color_tip, [self._opt_check('background-color')])

    def _create_audio_card(self, parent):
        px = self.px
        body = self.create_collapsible_card(
            parent, "Audio avancé", "codec, son sur les deux appareils, tampon",
            keys=('audio_codec', 'audio_dup', 'audio_buffer'))
        audio = [self._audio_check(), self._gate_check('audio')]
        grid = self._form_grid(body)
        codec = self._make_choice(grid, 'audio_codec', self.AUDIO_CODECS, 34)
        self._form_row(grid, 0, "Codec audio", codec)
        self._gate(codec, "Format du son envoyé par le téléphone. Opus convient à tout ; "
                          "FLAC est sans perte (latence plus élevée) ; RAW n’est pas "
                          "compressé et ne peut pas être enregistré en MP4.",
                   audio + [self._opt_check('audio-codec')], active='readonly')
        buf = self._make_value_combo(grid, 'audio_buffer', ['20', '50', '100', '200'],
                                     "Par défaut (50 ms)", 18)
        self._form_row(grid, 1, "Tampon audio (ms)", buf, last=True)
        self._gate(buf, "Plus bas : moins de décalage avec l’image, mais risque de "
                        "craquements (Wi-Fi). Plus haut : son plus stable.",
                   audio + [self._opt_check('audio-buffer')])
        self._adv_check(body, 'audio_dup', "Garder aussi le son sur le téléphone",
                        "Le son est joué sur le PC ET sur le téléphone (--audio-dup). "
                        "Utilise la source « Lecture » (certaines applications refusent "
                        "la capture).",
                        audio + [self._gate_check('playback'), self._opt_check('audio-dup')]
                        ).pack_configure(pady=(px(8), 0))

    def _create_gamepad_card(self, parent):
        px = self.px
        body = self.create_collapsible_card(
            parent, "Manette et OTG", "manette de jeu, contrôle sans débogage USB",
            keys=('gamepad',))
        grid = self._form_grid(body)
        pad = self._make_choice(grid, 'gamepad', self.GAMEPAD_MODES, 34)
        self._form_row(grid, 0, "Manette", pad, last=True)
        self._gate(pad, "Transmet au téléphone les manettes branchées au PC (Xbox, "
                        "PlayStation…) comme des manettes physiques (--gamepad=uhid).\n"
                        "AOA n’est pas proposé : sous Windows il ne fonctionne qu’en mode OTG.",
                   [self._control_check(), self._gate_check('uhid'), self._opt_check('gamepad')],
                   active='readonly')
        ttk.Label(body, text="Contrôle sans débogage USB (OTG)", style='Card.Strong.TLabel').pack(
            anchor='w', pady=(px(12), px(2)))
        self._muted(body, "Clavier et souris du PC simulés comme s’ils étaient branchés au "
                          "téléphone par un câble OTG. Pas de vidéo ni de son ; USB uniquement ; "
                          "pilote WinUSB (Zadig) requis sous Windows. S’ouvre toujours dans une "
                          "fenêtre séparée.", pady=(0, px(8)))
        btn = ttk.Button(body, text="Lancer le mode OTG…", command=self.launch_otg)
        btn.pack(anchor='w')
        self._gate(btn, "Ouvre une fenêtre scrcpy --otg (clavier et souris uniquement).",
                   [self._opt_check('otg')])

    def _create_power_card(self, parent):
        px = self.px
        body = self.create_collapsible_card(
            parent, "Alimentation", "écran allumé, mise en veille, extinction",
            keys=('keep_active', 'screen_off_timeout', 'power_off_on_close', 'no_power_on'))
        self._adv_check(body, 'keep_active', "Garder l’écran allumé (activité simulée)",
                        "Empêche la mise en veille en simulant une activité (--keep-active), "
                        "sur batterie comme en charge, sans modifier les réglages du "
                        "téléphone.\nRemplace « Garder le téléphone éveillé » (Affichage et "
                        "qualité), qui ne marche qu’en charge : les deux ne sont pas cochés "
                        "ensemble.",
                        [self._control_check(), self._opt_check('keep-active')])
        grid = self._form_grid(body, pady_top=px(8))
        timeout = self._make_value_combo(grid, 'screen_off_timeout',
                                         ['30', '60', '300', '600', '1800'],
                                         "Réglage du téléphone", 22)
        self._form_row(grid, 0, "Mise en veille après (s)", timeout, last=True)
        self._gate(timeout, "Délai de mise en veille de l’écran pendant le miroir, en secondes "
                            "(--screen-off-timeout). Le réglage du téléphone est rétabli à la "
                            "fermeture.", [self._opt_check('screen-off-timeout')])
        self._adv_check(body, 'power_off_on_close', "Éteindre l’écran du téléphone à la fermeture",
                        "Éteint l’écran du téléphone quand le miroir se ferme "
                        "(--power-off-on-close).",
                        [self._control_check(), self._opt_check('power-off-on-close')]
                        ).pack_configure(pady=(px(8), 0))
        self._adv_check(body, 'no_power_on', "Ne pas allumer l’écran au démarrage",
                        "Par défaut scrcpy allume l’écran du téléphone au lancement "
                        "(--no-power-on l’en empêche).", [self._opt_check('no-power-on')])

    def _create_troubleshoot_card(self, parent):
        px = self.px
        body = self.create_collapsible_card(
            parent, "Dépannage", "à utiliser seulement en cas de problème",
            keys=('ignore_video_encoder_constraints',))
        self._adv_check(body, 'ignore_video_encoder_constraints',
                        "Ignorer les limites annoncées par l’encodeur vidéo",
                        "Pour les téléphones qui annoncent des limites fausses (échec au "
                        "démarrage, résolution réduite) : --ignore-video-encoder-constraints.",
                        [self._opt_check('ignore-video-encoder-constraints')])
        self._muted(body, "Image noire, verte ou saccadée : « Décodage vidéo » sur Processeur "
                          "(Vidéo avancée). Échec avec H.265/AV1 : revenez à H.264. Les messages "
                          "de scrcpy sont dans le journal (bas de la fenêtre).", pady=(px(8), 0))

    # --- Zoom de la caméra (curseur <-> réglage texte) ---

    def _zoom_range(self):
        cams = self._cached('cameras') or []
        facing = self.config['camera_facing'].get()
        for cam in cams:
            if cam.zoom and cam.facing == facing:
                return cam.zoom
        return (1.0, 10.0)

    def _sync_camera_zoom_scale(self):
        if not hasattr(self, 'camera_zoom_scale'):
            return
        low, high = self._zoom_range()
        value = self.config['camera_zoom'].get().strip()
        try:
            zoom = float(value) if value else 1.0
        except ValueError:
            zoom = 1.0
        self._zoom_syncing = True
        try:
            self.camera_zoom_scale.configure(from_=low, to=high)
            self.camera_zoom_scale.set(min(max(zoom, low), high))
        finally:
            self._zoom_syncing = False
        self.camera_zoom_label.configure(text=f"× {zoom:g}" if value else "Par défaut")

    def _on_zoom_scale(self, raw):
        if getattr(self, '_zoom_syncing', False):
            return
        zoom = round(float(raw), 1)  # pas de 0,1 (ex. 0,67 : grand-angle du Pixel 7)
        value = '' if zoom == 1.0 else f"{zoom:g}"
        if value != self.config['camera_zoom'].get():
            self.config['camera_zoom'].set(value)

    def _pick_background_color(self):
        current = self.config['background_color'].get() or '#222222'
        try:
            _rgb, color = colorchooser.askcolor(color=current, parent=self.root,
                                                title="Couleur des bandes")
        except tk.TclError:
            color = None
        if color:
            self.config['background_color'].set(color.upper())

    # --- Listes lues sur l'appareil (scrcpy --list-*, lecture seule) ---

    def _device_cache_key(self):
        entry = self._selected_ready_entry() if hasattr(self, '_selected_ready_entry') else None
        if not entry:
            return None
        return self.profile_store.key_for(entry) or entry['serial']

    def _cached(self, kind):
        key = self._device_cache_key()
        return self._list_cache.get((key, kind)) if key else None

    def load_device_list(self, kind, on_done=None, force=False):
        """Lit une liste sur l'appareil sélectionné (thread), la met en cache par appareil
        puis appelle on_done(liste) dans le thread Tk."""
        serial = self.get_selected_serial()
        label = _LIST_LABELS[kind]
        if not serial:
            self.log(f"Liste des {label} : aucun appareil prêt", 'warning')
            return
        if getattr(self, '_adb_busy', False) or self._otg_active():
            self.log(f"Liste des {label} : ADB indisponible pour le moment", 'warning')
            return
        option = device_lists.LIST_OPTIONS[kind]
        if not scrcpy_cmd.is_option_supported(option, self.supported_options):
            self.log(f"Liste des {label} : non prise en charge par scrcpy "
                     f"{self.current_version}", 'warning')
            return
        key = (self._device_cache_key(), kind)
        if not force and key in self._list_cache:
            if on_done:
                on_done(self._list_cache[key])
            return
        if key in self._list_busy:
            return
        self._list_busy.add(key)
        self.log(f"Lecture de la liste des {label} du téléphone…", 'info')
        cmd = device_lists.list_command(os.path.join(self.scrcpy_dir, 'scrcpy.exe'), kind, serial)
        cwd = self.scrcpy_dir if os.path.isdir(self.scrcpy_dir) else None

        def worker():
            output, error = '', None
            try:
                result = subprocess.run(
                    cmd, capture_output=True, text=True, encoding='utf-8', errors='replace',
                    timeout=LIST_TIMEOUT, cwd=cwd, stdin=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0)
                output = (result.stdout or '') + (result.stderr or '')
            except Exception as e:
                error = str(e)
            try:
                self.root.after(0, lambda: finish(output, error))
            except (RuntimeError, tk.TclError):
                pass

        def finish(output, error):
            self._list_busy.discard(key)
            parsed = _PARSERS[kind](output)
            if error or not parsed:
                reason = error or device_lists.list_error(output) or "liste vide"
                self.log(f"Liste des {label} : {reason}", 'warning' if not error else 'error')
                if not parsed:
                    return
            self._list_cache[key] = parsed
            count = len(parsed) if not isinstance(parsed, dict) else sum(
                len(v) if isinstance(v, list) else 1 for v in parsed.values())
            self.log(f"Liste des {label} : {count} élément(s)", 'success')
            if on_done:
                on_done(parsed)

        threading.Thread(target=worker, daemon=True).start()

    def _on_device_lists_changed(self):
        """Changement d'appareil : listes du nouvel appareil (cache) dans les contrôles."""
        self._apps = self._cached('apps') or []
        self._fill_app_combo()
        self._fill_encoder_combo()
        displays = self._cached('displays')
        if displays and hasattr(self, 'display_id_combo'):
            self._on_displays_loaded(displays, quiet=True)
        self._sync_camera_zoom_scale()

    # Applications
    def load_apps(self, force=False):
        self.load_device_list('apps', self._on_apps_loaded, force=force)

    def _on_apps_loaded(self, apps):
        self._apps = list(apps)
        self._fill_app_combo()

    def _fill_app_combo(self, query=None):
        combo = getattr(self, 'start_app_combo', None)
        if combo is None:
            return
        if query is None:
            combo['values'] = [device_lists.app_label(a) for a in self._apps[:APP_LIST_LIMIT]]
        else:
            matches = device_lists.filter_apps(self._apps, query, APP_LIST_LIMIT)
            combo['values'] = [device_lists.app_label(a) for a in matches]
        self._show_app_value()

    def _app_for_package(self, package):
        return next((a for a in self._apps if a.package == package), None)

    def _show_app_value(self):
        combo = getattr(self, 'start_app_combo', None)
        if combo is None or self.root.focus_get() is combo:
            return
        value = self.config['start_app'].get()
        app = self._app_for_package(value)
        combo.set(device_lists.app_label(app) if app else value)

    def _make_app_picker(self, parent):
        """Liste déroulante des applications (saisie = recherche par nom ou package)."""
        combo = ttk.Combobox(parent, width=44)
        self.start_app_combo = combo
        var = self.config['start_app']

        def to_var(_event=None):
            value = device_lists.package_from_label(combo.get(), self._apps)
            if value != var.get():
                var.set(value)

        def on_focus_out(_event=None):
            to_var()
            self.root.after_idle(self._show_app_value)

        combo.bind('<<ComboboxSelected>>', to_var)
        combo.bind('<KeyRelease>', self._on_app_search_key)
        combo.bind('<FocusOut>', on_focus_out)
        var.trace_add('write', lambda *a: self._show_app_value())
        self._show_app_value()
        return combo

    def _on_app_search_key(self, event=None):
        """Saisie dans la liste des applications : filtre par nom / package (la valeur
        tapée est aussi utilisable telle quelle : package, ?nom, +package)."""
        if event is not None and getattr(event, 'keysym', '') in ('Up', 'Down', 'Return',
                                                                   'Escape', 'Tab'):
            return
        combo = self.start_app_combo
        text = combo.get()
        value = device_lists.package_from_label(text, self._apps)
        if value != self.config['start_app'].get():
            self.config['start_app'].set(value)
        matches = device_lists.filter_apps(self._apps, text, APP_LIST_LIMIT)
        combo['values'] = [device_lists.app_label(a) for a in matches]

    def launch_app_window(self):
        """Ouvre l'application choisie dans sa propre fenêtre (écran virtuel
        redimensionnable), sans modifier les réglages enregistrés."""
        package = device_lists.package_from_label(self.config['start_app'].get(), self._apps)
        if not package:
            self.log("Choisissez d’abord une application (liste ↻ ou nom du package)", 'warning')
            return
        if self.config['no_control'].get():
            self.log("Lecture seule activée : impossible de lancer une application", 'warning')
            return
        ok, reason = capabilities.feature_gates(self.current_caps())['new_display']
        if not ok:
            self.log(f"Application dans sa fenêtre : {reason.lower()}", 'error')
            return
        app = self._app_for_package(package.lstrip('+?'))
        extra = [f"--window-title={app.name}"] if app else []
        self.launch_scrcpy(embedded=False, extra_args=extra,
                           overrides=scrcpy_cmd.app_window_overrides(
                               package, self.config['new_display_size'].get().strip()))

    # Encodeurs
    def _on_encoders_loaded(self, encoders):
        self._fill_encoder_combo()
        codecs = device_lists.encoder_codecs(encoders)
        if codecs and hasattr(self, 'video_encoder_info'):
            self.video_encoder_info.configure(
                text="Codecs vidéo disponibles sur ce téléphone : "
                     + ", ".join(c.upper() for c in codecs)
                     + ". Si l’image ne s’affiche pas, revenez à H.264.")

    def _fill_encoder_combo(self):
        combo = getattr(self, 'video_encoder_combo', None)
        if combo is None:
            return
        encoders = self._cached('encoders')
        names = [e.name for e in device_lists.encoders_for(encoders, self.config['video_codec'].get())]
        combo['values'] = ["Automatique"] + names

    # Écrans
    def _on_displays_loaded(self, displays, quiet=False):
        combo = getattr(self, 'display_id_combo', None)
        if combo is None:
            return
        labels = [f"{d.id} ({d.size})" if d.size else str(d.id) for d in displays]
        combo['values'] = ["Principal"] + labels
        if not quiet and len(displays) <= 1:
            self.log("Un seul écran sur ce téléphone (écran principal)", 'info')

    # Caméras
    def load_camera_lists(self):
        def sizes_done(sizes):
            self._fill_camera_size_combo()
        self.load_device_list('cameras', lambda cams: self._on_cameras_loaded(cams), force=True)
        self.load_device_list('camera_sizes', sizes_done, force=True)

    def _on_cameras_loaded(self, cameras):
        parts = []
        for cam in cameras:
            fps = f", {'/'.join(str(f) for f in cam.fps)} i/s" if cam.fps else ''
            zoom = f", zoom ×{cam.zoom[0]:g}–{cam.zoom[1]:g}" if cam.zoom else ''
            parts.append(f"{cam.facing} {cam.id} : {cam.size}{fps}{zoom}")
        if parts and hasattr(self, 'camera_info'):
            self.camera_info.configure(text="Caméras : " + " · ".join(parts))
        self._sync_camera_zoom_scale()

    def _fill_camera_size_combo(self):
        combo = getattr(self, 'camera_size_combo', None)
        sizes = self._cached('camera_sizes')
        if combo is None or not sizes:
            return
        facing = self.config['camera_facing'].get()
        values = []
        for info in sizes.values():
            if info['facing'] == facing or not values:
                values = list(info['sizes'])
                if info['facing'] == facing:
                    break
        combo['values'] = ["Automatique"] + values

    # --- Mode OTG ---

    def _otg_active(self):
        proc = getattr(self, 'otg_process', None)
        return proc is not None and proc.poll() is None

    def launch_otg(self):
        """scrcpy --otg dans une fenêtre séparée, après avertissement."""
        if self._otg_active():
            self.log("Le mode OTG est déjà lancé", 'warning')
            return
        if self.is_recording():
            self.log("Mode OTG : arrêtez d’abord l’enregistrement en cours", 'warning')
            return
        if not messagebox.askokcancel("Contrôle sans débogage USB (OTG)", OTG_WARNING,
                                      icon='warning', parent=self.root):
            return
        entry = self._selected_ready_entry() if hasattr(self, '_selected_ready_entry') else None
        serial = entry['serial'] if entry and entry.get('transport') != 'wifi' else None
        settings = {k: v.get() for k, v in self.config.items()}
        cmd, messages = scrcpy_cmd.build_otg_command(
            os.path.join(self.scrcpy_dir, 'scrcpy.exe'), settings, serial=serial,
            supported_options=self.supported_options, version=self.current_version)
        for text, level in messages:
            self.log(text, level)
        if cmd is None:
            return
        if self._embedded_mirror_running():
            self.stop_embedded_scrcpy(quiet=True)
        if getattr(self, 'tether_running', lambda: False)():
            # scrcpy --otg arrete le serveur adb : le tunnel du partage serait coupe
            self.stop_tethering(reason="arrêté pour le mode OTG (ADB arrêté)", wait=True)
        self.log(f"Lancement OTG : {subprocess.list2cmdline(cmd)}", 'info')
        try:
            self.otg_process = self.spawn_scrcpy(cmd)
        except Exception as e:
            self.log(f"Erreur : {e}", 'error')
            return
        self.log("Mode OTG lancé : détection des appareils ADB en pause", 'success')
        self._update_advanced_widgets()
        self.root.after(1000, self._watch_otg)

    def _watch_otg(self):
        if self._otg_active():
            self.root.after(1000, self._watch_otg)
            return
        self.otg_process = None
        self.log("Mode OTG terminé : reprise de la détection des appareils", 'info')
        self._update_advanced_widgets()
        self.refresh_devices()
