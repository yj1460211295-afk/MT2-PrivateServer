# -*- coding: utf-8 -*-
"""Patch GameSDK.pay() in client-src to bypass dead official pay SDK and auto-succeed via UnitySendMessage."""
import pathlib
import re

GAMESDK_PATH = pathlib.Path(__file__).resolve().parent.parent / "client-src" / "smali" / "com" / "locojoy" / "sdk" / "GameSDK.smali"

REPLACEMENT_BODY = """    .line 288
    new-instance v0, Ljava/lang/StringBuilder;

    const-string v1, "1 "

    invoke-direct {v0, v1}, Ljava/lang/StringBuilder;-><init>(Ljava/lang/String;)V

    if-eqz p0, :cond_use_ext

    invoke-virtual {p0}, Ljava/lang/String;->length()I

    move-result v1

    if-lez v1, :cond_use_ext

    invoke-virtual {v0, p0}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    if-eqz p13, :goto_send

    invoke-virtual {p13}, Ljava/lang/String;->length()I

    move-result v1

    if-lez v1, :goto_send

    const-string v1, "|"

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p13}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    goto :goto_send

    :cond_use_ext
    if-eqz p12, :goto_send

    invoke-virtual {v0, p12}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    :goto_send
    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object v0

    const-string v1, "SDKCallBack"

    const-string p0, "payCb"

    invoke-static {v1, p0, v0}, Lcom/unity3d/player/UnityPlayer;->UnitySendMessage(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)V

    return-void"""


def main() -> int:
    text = GAMESDK_PATH.read_text(encoding="utf-8")
    if 'const-string v1, "|"' in text and 'const-string p0, "payCb"' in text:
        print("GameSDK.pay() already patched.")
        return 0

    pattern = re.compile(
        r"(\.method public static pay\(.*?invoke-static \{v0\}, Lcom/locojoy/sdk/GameSDK;->gameSdkLog\(Ljava/lang/String;\)V\s*\r?\n)(.*?)(\r?\n\.end method)",
        re.DOTALL,
    )
    m = pattern.search(text)
    if not m:
        raise RuntimeError("Could not locate GameSDK.pay() body in GameSDK.smali")

    new_text = text[:m.start(2)] + "\n" + REPLACEMENT_BODY + m.group(3) + text[m.end(3):]
    GAMESDK_PATH.write_text(new_text, encoding="utf-8")
    print("Patched GameSDK.pay() successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
