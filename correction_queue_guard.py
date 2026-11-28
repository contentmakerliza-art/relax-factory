"""A queued source returned for correction must never begin a new upload."""
def returned(info):
    return ((info or {}).get('approval') or {}).get('status') in ('правка','снято','отклонено')

def install(namespace):
    if namespace.get('_correction_guard_installed'):return
    original_next=namespace['_q_next'];original_step=namespace['_q_step']
    def hold(item):
        namespace['_q_fail'](item,'Проба возвращена на правку. Старая версия не будет отправлена; нужна новая одобренная проба.')
    def next_item():
        for item in namespace['queue_items']:
            if item['status']=='ждёт' and returned(namespace['jobs'].get(item['source'])):
                hold(item)
        return original_next()
    def step(item):
        if item['status'] in ('рендер','проверка') and returned(namespace['jobs'].get(item['source'])):
            hold(item);return
        return original_step(item)
    namespace['_q_next']=next_item;namespace['_q_step']=step
    namespace['_correction_guard_installed']=True
    from cabin_audio_policy import install as install_audio_policy
    install_audio_policy(namespace)
