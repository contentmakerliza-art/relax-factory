"""Owner's explicit 2026-11-28 Cabin jazz/fireplace experiment."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import time
import uuid
from fastapi import Depends, HTTPException

VERSION = '2026-11-28-alternate-jazz-fireplace-v1'


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def write(path, value):
    tmp = path.with_name(path.name + '.tmp-' + uuid.uuid4().hex)
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2))
    os.replace(tmp, path)


def eligible(item):
    return item.get('user') == 'Quiet_Pines' and item.get('status') == 'ждёт' and not item.get('job') and not item.get('ready')


def audio_error(folder, record):
    tracks = sorted((folder / 'tracks').glob('*'))
    ambient = sorted((folder / 'ambient').glob('*'))
    meta = json.loads((folder / 'job.json').read_text())
    if record['audio_mode'] == 'jazz':
        if ambient or len(tracks) != len(record['tracks']):
            return 'Джазовый рецепт заменён или неполон'
        if meta['settings'].get('loudness') != -19:
            return 'Уровень джаза не соответствует рецепту'
        for track in record['tracks']:
            path = folder / 'tracks' / track['name']
            if not path.is_file() or path.stat().st_size != track['bytes'] or digest(path) != track['sha256']:
                return 'Полный джазовый трек отсутствует'
    elif tracks or len(ambient) != 1 or digest(ambient[0]) != record['fireplace_sha256']:
        return 'Рецепт камина не соответствует плану'
    return ''


def metadata(item, mode):
    if mode != 'jazz':
        return
    title = item['title']
    for old in ('Fireplace & Snowfall, Sleeping Cat', 'Gentle Crackling Fireplace', 'Crackling Fireplace', 'Fireplace Sounds'):
        title = title.replace(old, 'Soft Jazz & Snowfall')
    if 'jazz' not in title.lower():
        title = title.split(' | ')[0] + ' | Soft Jazz & Snowfall | 3 Hours'
    item['title'] = title[:100]
    scene = title.split(' | ')[0].replace('Christmas in the ', '').replace('Christmas ', '')
    item['description'] = (
        f'Enjoy three hours of soft instrumental jazz in the {scene}, with a sleeping cat, a warm fireplace and snowfall outside. '
        'This Christmas cabin scene pairs a quiet winter view with gentle jazz for reading, studying and unhurried evenings.\n\n'
        'Settle into the warm room while fine snow falls beyond the windows. The cat rests beside the hearth, and the winter landscape stays outside. '
        'Use the music as a comfortable backdrop for a book, a writing session, quiet work or a slow break at home.\n\n'
        'The soundtrack uses complete instrumental jazz tracks from our saved winter and Christmas jazz collection. '
        'There is no talking, added wind or blizzard sound. The visible fireplace belongs to the scene; a separate fireplace recording is not mixed into this musical edition.\n\n'
        'Keep the listening volume comfortable for your room. The three-hour format leaves time to focus, relax or wind down without changing videos. '
        'Explore the companion fireplace-only editions on Quiet Pines Cabin when you prefer natural crackling sounds without music.\n\n'
        'Quiet Pines Cabin alternates jazz and fireplace-only winter rooms.\n\n#ChristmasJazz #CozyCabin #WinterJazz')
    item['tags'] = ['christmas cabin jazz', 'soft instrumental jazz', 'christmas jazz', 'winter jazz', 'jazz for reading', 'jazz for studying', 'cozy cabin ambience', 'snowy cabin', 'sleeping cat', 'winter cabin jazz', 'relaxing jazz music', '3 hour jazz', 'quiet pines cabin']


def apply_one(item, index, data, jobs, config, save):
    if not eligible(item):
        raise ValueError('Публикация уже начата или отправлена')
    source = item['source']; folder = data / source
    info = jobs[source]
    if (info.get('approval') or {}).get('status') != 'одобрено':
        raise ValueError('Точная видеопроба не одобрена')
    mode = 'jazz' if index % 2 == 0 else 'fireplace_only'
    record_path = folder / 'cabin-audio-mode.json'
    if record_path.exists():
        prior = json.loads(record_path.read_text())
        if prior.get('version') == VERSION and prior.get('sequence') == index and prior.get('publish_at') == item['publish_at']:
            if error := audio_error(folder, prior):
                raise ValueError(error)
            return prior
        raise ValueError('Уже существует другое назначение; нужен явный пересчёт плана')
    backup = folder / 'audio-history' / ('alternation-' + uuid.uuid4().hex)
    backup.mkdir(parents=True)
    for name in ('job.json', 'background-audio.json', 'imported-recipe.json', 'codex-publication-recipe.json'):
        if (folder / name).exists():
            shutil.copy2(folder / name, backup / name)
    original_meta = json.loads((folder / 'job.json').read_text())
    preview = info['job'].output
    record = dict(version=VERSION, sequence=index, audio_mode=mode, source=source,
        publish_at=item['publish_at'], preview_sha256=digest(preview), approval=original_meta.get('approval'),
        backup=str(backup.relative_to(folder)), configured_at=time.time())
    if mode == 'jazz':
        bank = Path(config['jazz_bank'])
        album = config['tracks']
        offset = (index // 2) % len(album)
        ordered = album[offset:] + album[:offset]
        staged = folder / ('tracks-stage-' + uuid.uuid4().hex); staged.mkdir()
        tracks = []
        for n, track in enumerate(ordered, 1):
            src = bank / track['name']
            if track['seconds'] <= 30 or digest(src) != track['sha256']:
                raise ValueError('Неполный или изменённый джазовый исходник')
            name = f'{n:03d} — ' + track['name']
            os.link(src, staged / name)
            tracks.append(dict(track, name=name))
        for kind in ('tracks', 'ambient'):
            if (folder / kind).exists():
                (folder / kind).rename(backup / kind)
        staged.rename(folder / 'tracks'); (folder / 'ambient').mkdir()
        job = info['job']; job.tracks = sorted((folder / 'tracks').iterdir()); job.ambient = []
        job.settings.loudness = -19; job.settings.ambient_level = 0; job.settings.track_crossfade = 3; job.settings.shuffle_tracks = False
        info['tracks'] = len(tracks)
        record.update(tracks=tracks, jazz_bank=str(bank), album_source=config['album_source'], loudness_lufs=-19)
        write(folder / 'background-audio.json', dict(audio_mode='jazz', music=True, tracks=tracks, version=VERSION))
    else:
        ambient = sorted((folder / 'ambient').iterdir())
        if list((folder / 'tracks').iterdir()) or len(ambient) != 1 or digest(ambient[0]) != config['fireplace_sha256']:
            raise ValueError('Ожидался утверждённый камин №9')
        record.update(tracks=[], fireplace_sha256=config['fireplace_sha256'])
    metadata(item, mode)
    save(source, info)
    # Verify persistence even if legacy save_job swallowed an IO error.
    after = json.loads((folder / 'job.json').read_text())
    if after.get('approval') != original_meta.get('approval') or digest(preview) != record['preview_sha256']:
        raise ValueError('Одобрение или проба изменились')
    if mode == 'jazz' and after['settings']['loudness'] != -19:
        raise ValueError('Уровень джаза не сохранился')
    write(record_path, record)
    for recipe in folder.glob('*recipe*.json'):
        value = json.loads(recipe.read_text()); value.update(audio_mode=mode, audio_policy_version=VERSION)
        if mode == 'jazz':
            value.update(music_from_full_tracks=True, full_tracks=record['tracks'], loudness_lufs=-19)
        write(recipe, value)
    return record


def install(ns):
    data = Path(ns['DATA']); lock = ns['qlock']; app = ns['app']
    config_path = data / 'cabin-audio-experiment.json'
    def config():
        return json.loads(config_path.read_text()) if config_path.exists() else None
    def assign(item):
        cfg = config()
        if not cfg or item.get('user') != 'Quiet_Pines':
            return
        plan = cfg.setdefault('assignments', {})
        if item['source'] in plan:
            index = plan[item['source']]['sequence']
        else:
            if plan and item['publish_at'] <= max(x['publish_at'] for x in plan.values()):
                raise ValueError('Вставка в середину эксперимента требует пересчёта')
            index = max((x['sequence'] for x in plan.values()), default=-1) + 1
        record = apply_one(item, index, data, ns['jobs'], cfg, ns['save_job'])
        plan[item['source']] = {k:record[k] for k in ('sequence', 'audio_mode', 'publish_at')}
        write(config_path, cfg)
        return record
    original_new = ns['_q_new']; original_start = ns['_q_start_render']
    def new(*args, **kwargs):
        with lock:
            result = original_new(*args, **kwargs)
            item = next(x for x in ns['queue_items'] if x['id'] == result['id'])
            if item.get('user') == 'Quiet_Pines' and config():
                try:
                    assign(item); ns['_q_save']()
                except Exception as error:
                    ns['_q_fail'](item, 'Назначение звука Cabin: ' + str(error)); ns['_q_save']()
                return ns['_q_public'](item)
            return result
    def start(item):
        if item.get('user') == 'Quiet_Pines' and config():
            try:
                record = assign(item)
                if error := audio_error(data / item['source'], record):
                    raise ValueError(error)
            except Exception as error:
                ns['_q_fail'](item, 'Проверка звука Cabin: ' + str(error)); return
        return original_start(item)
    ns['_q_new'] = new; ns['_q_start_render'] = start
    import background_audio
    original_eligible = background_audio.eligible
    def background_eligible(source, *args):
        path = data / source / 'cabin-audio-mode.json'
        if path.exists() and json.loads(path.read_text()).get('audio_mode') == 'jazz':
            raise HTTPException(409, 'Музыкальный выпуск Cabin: замена альбома одним камином запрещена')
        return original_eligible(source, *args)
    background_audio.eligible = background_eligible

    @app.post('/cabin-audio/apply-plan', dependencies=[Depends(ns['check'])])
    def apply_plan():
        with lock:
            cfg = config()
            if not cfg:
                raise HTTPException(400, 'Нет проверенной библиотеки и плана')
            rows = sorted((x for x in ns['queue_items'] if eligible(x)), key=lambda x:x['publish_at'])
            protected = [x for x in ns['queue_items'] if x.get('user') == 'Quiet_Pines' and not eligible(x)]
            before = json.loads(json.dumps(protected))
            records = []
            for row in rows:
                records.append(assign(row))
                ns['_q_save']()
            if protected != before:
                raise RuntimeError('Защищённые публикации изменились')
            return dict(version=VERSION, count=len(records), assignments=[{k:r[k] for k in ('source','publish_at','audio_mode','sequence')} for r in records])
