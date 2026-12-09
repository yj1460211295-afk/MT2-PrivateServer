.class public final Lcom/locojoy/sdk/SplashActivity;
.super Landroid/app/Activity;
.source "SplashActivity.kt"


# annotations
.annotation runtime Lkotlin/Metadata;
    d1 = {
        "\u0000\u0018\n\u0002\u0018\u0002\n\u0002\u0018\u0002\n\u0002\u0008\u0002\n\u0002\u0010\u0002\n\u0000\n\u0002\u0018\u0002\n\u0000\u0018\u00002\u00020\u0001B\u0005\u00a2\u0006\u0002\u0010\u0002J\u0012\u0010\u0003\u001a\u00020\u00042\u0008\u0010\u0005\u001a\u0004\u0018\u00010\u0006H\u0014\u00a8\u0006\u0007"
    }
    d2 = {
        "Lcom/locojoy/sdk/SplashActivity;",
        "Landroid/app/Activity;",
        "()V",
        "onCreate",
        "",
        "savedInstanceState",
        "Landroid/os/Bundle;",
        "game-connector-mt2_release"
    }
    k = 0x1
    mv = {
        0x1,
        0x8,
        0x0
    }
    xi = 0x30
.end annotation


# direct methods
.method public constructor <init>()V
    .locals 0

    .line 12
    invoke-direct {p0}, Landroid/app/Activity;-><init>()V

    return-void
.end method


# virtual methods
.method protected onCreate(Landroid/os/Bundle;)V
    .locals 2

    .line 15
    invoke-super {p0, p1}, Landroid/app/Activity;->onCreate(Landroid/os/Bundle;)V

    .line 16
    new-instance p1, Lcom/locojoy/core/DataStoreHelper;

    move-object v0, p0

    check-cast v0, Landroid/content/Context;

    invoke-direct {p1, v0}, Lcom/locojoy/core/DataStoreHelper;-><init>(Landroid/content/Context;)V

    const-string v1, "agree"

    .line 18
    invoke-virtual {p1, v1}, Lcom/locojoy/core/DataStoreHelper;->getBoolean(Ljava/lang/String;)Z

    move-result v1

    if-eqz v1, :cond_0

    const-string p1, "LocojoySDK"

    const-string v1, "\u76f4\u63a5\u8fdb\u5165\u6e38\u620f"

    .line 19
    invoke-static {p1, v1}, Landroid/util/Log;->d(Ljava/lang/String;Ljava/lang/String;)I

    .line 20
    new-instance p1, Landroid/content/Intent;

    const-class v1, Lcom/locojoy/sdk/MainActivity;

    invoke-direct {p1, v0, v1}, Landroid/content/Intent;-><init>(Landroid/content/Context;Ljava/lang/Class;)V

    invoke-virtual {p0, p1}, Lcom/locojoy/sdk/SplashActivity;->startActivity(Landroid/content/Intent;)V

    .line 21
    invoke-virtual {p0}, Lcom/locojoy/sdk/SplashActivity;->finish()V

    goto :goto_0

    .line 23
    :cond_0
    move-object v0, p0

    check-cast v0, Landroid/app/Activity;

    new-instance v1, Lcom/locojoy/sdk/SplashActivity$onCreate$1;

    invoke-direct {v1, p1, p0}, Lcom/locojoy/sdk/SplashActivity$onCreate$1;-><init>(Lcom/locojoy/core/DataStoreHelper;Lcom/locojoy/sdk/SplashActivity;)V

    check-cast v1, Lcom/locojoy/connector/domestic/view/AgreeListener;

    invoke-static {v0, v1}, Lcom/locojoy/connector/domestic/UtilsKt;->showUserAgreementDialog(Landroid/app/Activity;Lcom/locojoy/connector/domestic/view/AgreeListener;)V

    :goto_0
    return-void
.end method
