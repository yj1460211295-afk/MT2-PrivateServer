import re, io, sys

p = r'C:\Users\sy\Documents\deepseek-harness\default-workspace\mt2\decoded_cracked\smali\com\locojoy\sdk\SplashActivity.smali'
s = io.open(p, encoding='utf-8').read()

new_method = """.method protected onCreate(Landroid/os/Bundle;)V
    .locals 2

    invoke-super {p0, p1}, Landroid/app/Activity;->onCreate(Landroid/os/Bundle;)V

    new-instance p1, Landroid/content/Intent;

    const-class v0, Lcom/locojoy/sdk/MainActivity;

    invoke-direct {p1, p0, v0}, Landroid/content/Intent;-><init>(Landroid/content/Context;Ljava/lang/Class;)V

    invoke-virtual {p0, p1}, Lcom/locojoy/sdk/SplashActivity;->startActivity(Landroid/content/Intent;)V

    invoke-virtual {p0}, Lcom/locojoy/sdk/SplashActivity;->finish()V

    return-void
.end method
"""

m = re.search(r'\.method protected onCreate\(Landroid/os/Bundle;\)V.*?\.end method\n', s, re.S)
if not m:
    print('NO MATCH')
    sys.exit(1)
s = s[:m.start()] + new_method + s[m.end():]
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('patched SplashActivity')
