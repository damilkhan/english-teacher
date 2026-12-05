# -*- coding: utf-8 -*-
# =========================================================
# TESTS/TEST_CLOUD_CHAT.PY - облачная развилка «Свободного общения»
# =========================================================
#   python tests\test_cloud_chat.py
#
# Решение ученика 05.12.2026: болтовня может идти в облако, уроки — НЕТ.
# Проверяем БЕЗ сети, без Tk и на ВРЕМЕННЫХ файлах (живые настройки и
# счётчик не трогаем).
#
#   1) развилка: нет ключа -> локальный путь, ошибка понятна;
#   2) адрес чата собирается из того, что дал ученик;
#   3) счётчик расхода: токены складываются, деньги считаются по цене;
#   4) промпт преподавателя: болтовня + поправка одной ошибки;
#   5) контроллер: облако только в режиме «free», промпт урока не изменился.
# =========================================================

import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

for _stream in (sys.stdout, sys.stderr):
    try:
        if _stream.encoding and _stream.encoding.lower() != "utf-8":
            _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import cloud_chat                                          # noqa: E402
import prompt_builder                                      # noqa: E402
import settings_store                                      # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  \u2705 " if ok else "  \u274c ") + name
          + ("" if ok else "  <- " + str(detail)))
    if not ok:
        FAILED.append(name)
    return ok


class Temporary(object):
    """Временные settings.json и cloud_usage.json на время теста."""

    def __enter__(self):
        self.folder = tempfile.mkdtemp(prefix="et_cloud_")
        self.settings = settings_store.SETTINGS_PATH
        self.usage = cloud_chat.USAGE_PATH
        settings_store.SETTINGS_PATH = os.path.join(self.folder, "settings.json")
        cloud_chat.USAGE_PATH = os.path.join(self.folder, "cloud_usage.json")
        return self

    def __exit__(self, *a):
        settings_store.SETTINGS_PATH = self.settings
        cloud_chat.USAGE_PATH = self.usage
        return False


def test_branch():
    print("\n[1] Развилка: ключ решает, куда идёт беседа")
    with Temporary():
        ready, why = cloud_chat.is_ready()
        check("без ключа облако не готово", ready is False, ready)
        check("причина названа по-русски", "ключ" in why, why)
        check("make_client без ключа -> (None, причина)",
              cloud_chat.make_client()[0] is None, cloud_chat.make_client())
        check("status_line говорит про выключенное облако",
              "Облако выключено" in cloud_chat.status_line(),
              cloud_chat.status_line())

        settings_store.set_cloud(cloud_api_key="test-key-123")
        ready, why = cloud_chat.is_ready()
        check("с ключом облако готово", ready is True, why)

        settings_store.set_cloud(cloud_enabled=False)
        ready, why = cloud_chat.is_ready()
        check("выключатель работает", ready is False and "выключено" in why, why)


def test_url():
    print("\n[2] Адрес чата: из любого базового адреса")
    with Temporary():
        settings_store.set_cloud(cloud_base_url="https://api.deepseek.com")
        check("базовый адрес -> /v1/chat/completions",
              cloud_chat.chat_url() == "https://api.deepseek.com/v1/chat/completions",
              cloud_chat.chat_url())
        settings_store.set_cloud(cloud_base_url="https://api.deepseek.com/")
        check("лишний слэш не ломает",
              cloud_chat.chat_url() == "https://api.deepseek.com/v1/chat/completions",
              cloud_chat.chat_url())
        settings_store.set_cloud(
            cloud_base_url="https://x.example/v1/chat/completions")
        check("полный адрес не дублируется",
              cloud_chat.chat_url() == "https://x.example/v1/chat/completions",
              cloud_chat.chat_url())


def test_usage():
    print("\n[3] Счётчик расхода: токены и деньги")
    with Temporary():
        check("пустой счётчик", cloud_chat.usage()["total"]["in"] == 0)
        cloud_chat.record_usage({"prompt_tokens": 1000, "completion_tokens": 200})
        cloud_chat.record_usage({"prompt_tokens": 500, "completion_tokens": 100})
        info = cloud_chat.usage()
        check("вход сложился", info["total"]["in"] == 1500, info["total"])
        check("выход сложился", info["total"]["out"] == 300, info["total"])
        check("вызовы посчитаны", info["total"]["calls"] == 2, info["total"])
        # 1500/1e6*0.27 + 300/1e6*1.10 = 0.000405 + 0.00033
        expect = 1500 / 1e6 * 0.27 + 300 / 1e6 * 1.10
        check("деньги по цене из настроек",
              abs(info["total"]["cost"] - expect) < 1e-9, info["total"]["cost"])
        check("сегодняшний расход равен общему (тот же день)",
              info["today"]["in"] == 1500, info["today"])
        check("пустой usage не пишется",
              cloud_chat.record_usage({}) is None)
        corrupt = [None, "строка", [1, 2], {"prompt_tokens": "abc"}]
        for bad in corrupt:
            cloud_chat.record_usage(bad)
        check("мусор в usage не роняет счётчик",
              cloud_chat.usage()["total"]["in"] == 1500, cloud_chat.usage()["total"])


def test_prompt():
    print("\n[4] Промпт преподавателя: правила и УРОВЕНЬ из профиля")
    text = cloud_chat.FREE_PROMPT
    check("держит разговор", "KEEP THE CONVERSATION GOING" in text)
    check("просит ОДИН вопрос за ход", "Never ask two questions" in text)
    check("поправляет по ходу", "Small fix" in text)
    check("не больше одной правки", "at most ONE thing per turn" in text)
    check("без thought-тегов", "Do not use thought tags" in text)
    check("уровень — подстановка, а не константа",
          "{level}" in text and "{guidance}" in text, text[:200])

    a1 = cloud_chat.free_prompt("A1")
    b2 = cloud_chat.free_prompt("B2")
    check("A1 даёт подсказку A1", "A1" in a1 and "Present Simple" in a1, a1[:200])
    check("B2 даёт другую подсказку",
          "B2" in b2 and "Present Simple" not in b2, b2[:200])
    check("уровни не совпадают", a1 != b2)
    none = cloud_chat.free_prompt(None)
    check("без уровня не выдумывает A2", "A2" not in none, none[:200])
    check("без уровня говорит «простой английский»",
          "simple, everyday English" in none, none[:200])
    check("американский вариант назван",
          "American English" in cloud_chat.free_prompt("A2"))


def test_controller():
    print("\n[5] Контроллер: облако только в свободном общении")
    from controllers.chat_controller import ChatController

    class FakeLLM(object):
        last_usage = {}

        def complete(self, *a, **k):
            return True, "ok"

    local = FakeLLM()
    free = FakeLLM()
    chat = ChatController(llm=local, mode="free", user_id=None)
    check("без облачного клиента — локально", chat.uses_cloud() is False)

    chat.set_free_client(free, cloud_chat.FREE_PROMPT)
    check("в свободном общении — облако", chat.uses_cloud() is True)

    chat.set_mode("lesson")
    check("в уроке — НИКОГДА облако (решение 05.12)", chat.uses_cloud() is False)

    chat.set_mode("free")
    chat.set_free_client(None, "")
    check("клиент убрали — снова локально", chat.uses_cloud() is False)

    with Temporary():
        cloud_prompt = prompt_builder.build_prompt_parts(
            "free", {}, free_teacher=cloud_chat.FREE_PROMPT)["stable"]
        local_prompt = prompt_builder.build_prompt_parts("free", {})["stable"]
    check("облачный промпт содержит правила беседы",
          "KEEP THE CONVERSATION GOING" in cloud_prompt)
    check("локальный промпт НЕ изменился байт-в-байт",
          "friendly AI companion" in local_prompt
          and "KEEP THE CONVERSATION GOING" not in local_prompt)


def test_key_header():
    print("\\n[6] Ключ уходит в заголовке, локальный путь — без него")
    import llm_client

    calls = []

    class FakeResp(object):
        status_code = 200
        content = b"{}"

        def json(self):
            return {"choices": [{"message": {"content": "ok"}}],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 5}}

    class FakeHTTP(object):
        trust_env = True

        def post(self, url, **kw):
            calls.append(kw)
            return FakeResp()

    def make(api_key=None):
        client = llm_client.LLMClient(url="http://x/v1/chat/completions",
                                      api_key=api_key)
        client._http = FakeHTTP()
        return client

    calls.clear()
    client = make(api_key="secret-key")
    client.complete("hi")
    sent = calls[-1].get("headers") or {}
    check("облако шлёт Authorization",
          sent.get("Authorization") == "Bearer secret-key", sent)
    check("usage сохранился на клиенте",
          client.last_usage.get("prompt_tokens") == 10, client.last_usage)

    calls.clear()
    local = make()
    local.complete("hi")
    check("локальный путь без заголовка", "headers" not in calls[-1], calls[-1])


def main():
    print("=" * 62)
    print("ТЕСТ: облачная развилка «Свободного общения»")
    print("=" * 62)
    test_branch()
    test_url()
    test_usage()
    test_prompt()
    test_controller()
    test_key_header()
    print("\n" + "=" * 62)
    if FAILED:
        print("\u274c ПРОВАЛЕНО: %d" % len(FAILED))
        for name in FAILED:
            print("   - " + name)
        return 1
    print("\u2705 ВСЕ ПРОВЕРКИ ПРОЙДЕНЫ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
