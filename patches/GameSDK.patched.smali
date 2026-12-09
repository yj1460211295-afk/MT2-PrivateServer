.class public Lcom/locojoy/sdk/GameSDK;
.super Ljava/lang/Object;
.source "GameSDK.java"


# annotations
.annotation system Ldalvik/annotation/MemberClasses;
    value = {
        Lcom/locojoy/sdk/GameSDK$SdkCallback;,
        Lcom/locojoy/sdk/GameSDK$MapData;
    }
.end annotation


# static fields
.field private static final CREATE_ROLE:I = 0x6

.field private static final Custom_Service:I = 0xd

.field private static final ENTER_GAME:I = 0x7

.field private static final ENTER_PLATFORM:I = 0x9

.field private static final EXIT:I = 0x5

.field private static final FAILED:Ljava/lang/String; = "0"

.field private static final INIT:I = 0x0

.field private static final LOGIN:I = 0x1

.field private static final LOGOUT:I = 0x3

.field private static final OBJECT:Ljava/lang/String; = "SDKCallBack"

.field private static final Other_Fun:I = 0xc

.field private static final PAY:I = 0x4

.field private static final RECORD_ROLE:I = 0x8

.field private static final SHOW_AGREEMENT:I = 0xa

.field private static final SUCCESS:Ljava/lang/String; = "1"

.field private static final SWITCH_ACCOUNT:I = 0xb

.field private static final WX_LOGIN:I = 0x2

.field private static final handler:Landroid/os/Handler;

.field private static isInit:Z = false

.field private static isLogin:Z = false

.field private static localActivity:Landroid/app/Activity;

.field private static locojoySDK:Lcom/locojoy/connector/LocojoyConnector;


# direct methods
.method static constructor <clinit>()V
    .locals 3

    .line 61
    new-instance v0, Landroid/os/Handler;

    invoke-static {}, Landroid/os/Looper;->myLooper()Landroid/os/Looper;

    move-result-object v1

    new-instance v2, Lcom/locojoy/sdk/GameSDK$1;

    invoke-direct {v2}, Lcom/locojoy/sdk/GameSDK$1;-><init>()V

    invoke-direct {v0, v1, v2}, Landroid/os/Handler;-><init>(Landroid/os/Looper;Landroid/os/Handler$Callback;)V

    sput-object v0, Lcom/locojoy/sdk/GameSDK;->handler:Landroid/os/Handler;

    return-void
.end method

.method public constructor <init>()V
    .locals 0

    .line 29
    invoke-direct {p0}, Ljava/lang/Object;-><init>()V

    return-void
.end method

.method public static IsInited()Z
    .locals 1

    const-string v0, "IsInited"

    .line 218
    invoke-static {v0}, Lcom/locojoy/sdk/GameSDK;->gameSdkLog(Ljava/lang/String;)V

    .line 219
    sget-boolean v0, Lcom/locojoy/sdk/GameSDK;->isInit:Z

    return v0
.end method

.method public static SDKisLogin()Z
    .locals 1

    const-string v0, "SDKisLogin"

    .line 223
    invoke-static {v0}, Lcom/locojoy/sdk/GameSDK;->gameSdkLog(Ljava/lang/String;)V

    .line 224
    sget-boolean v0, Lcom/locojoy/sdk/GameSDK;->isLogin:Z

    return v0
.end method

.method static synthetic access$000()Lcom/locojoy/connector/LocojoyConnector;
    .locals 1

    .line 29
    sget-object v0, Lcom/locojoy/sdk/GameSDK;->locojoySDK:Lcom/locojoy/connector/LocojoyConnector;

    return-object v0
.end method

.method static synthetic access$102(Z)Z
    .locals 0

    .line 29
    sput-boolean p0, Lcom/locojoy/sdk/GameSDK;->isInit:Z

    return p0
.end method

.method static synthetic access$202(Z)Z
    .locals 0

    .line 29
    sput-boolean p0, Lcom/locojoy/sdk/GameSDK;->isLogin:Z

    return p0
.end method

.method public static createRoleStat(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)V
    .locals 2

    .line 307
    new-instance v0, Ljava/lang/StringBuilder;

    const-string v1, "createRoleStat roleId="

    invoke-direct {v0, v1}, Ljava/lang/StringBuilder;-><init>(Ljava/lang/String;)V

    invoke-virtual {v0, p0}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    const-string v1, " roleName="

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    const-string v1, " roleLevel="

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    const-string v1, " serverId="

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p3}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    const-string v1, " serverName="

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p4}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    const-string v1, " roleTime="

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p5}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    const-string v1, " roleBalance="

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p6}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    const-string v1, " roleUpTime="

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p7}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object v0

    invoke-static {v0}, Lcom/locojoy/sdk/GameSDK;->gameSdkLog(Ljava/lang/String;)V

    .line 309
    new-instance v0, Ljava/util/HashMap;

    invoke-direct {v0}, Ljava/util/HashMap;-><init>()V

    .line 310
    sget-object v1, Lcom/locojoy/core/GameMap;->ROLE_ID:Ljava/lang/String;

    invoke-interface {v0, v1, p0}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 311
    sget-object p0, Lcom/locojoy/core/GameMap;->ROLE_NAME:Ljava/lang/String;

    invoke-interface {v0, p0, p1}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 312
    sget-object p0, Lcom/locojoy/core/GameMap;->ROLE_LEVEL:Ljava/lang/String;

    invoke-interface {v0, p0, p2}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 313
    sget-object p0, Lcom/locojoy/core/GameMap;->SERVER_ID:Ljava/lang/String;

    invoke-interface {v0, p0, p3}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 314
    sget-object p0, Lcom/locojoy/core/GameMap;->SERVER_NAME:Ljava/lang/String;

    invoke-interface {v0, p0, p4}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 315
    sget-object p0, Lcom/locojoy/core/GameMap;->ROLE_TIME:Ljava/lang/String;

    invoke-interface {v0, p0, p5}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 316
    sget-object p0, Lcom/locojoy/core/GameMap;->ROLE_BALANCE:Ljava/lang/String;

    invoke-interface {v0, p0, p6}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 317
    sget-object p0, Lcom/locojoy/core/GameMap;->ROLE_UP_TIME:Ljava/lang/String;

    invoke-interface {v0, p0, p7}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    const/4 p0, 0x6

    .line 318
    invoke-static {p0, v0}, Lcom/locojoy/sdk/GameSDK;->handlerWithData(ILjava/util/Map;)V

    return-void
.end method

.method public static customService(Ljava/lang/String;Ljava/lang/String;)V
    .locals 2

    .line 365
    new-instance v0, Ljava/lang/StringBuilder;

    const-string v1, "customService ="

    invoke-direct {v0, v1}, Ljava/lang/StringBuilder;-><init>(Ljava/lang/String;)V

    invoke-virtual {v0, p0}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    const-string v1, " param: "

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object v0

    invoke-static {v0}, Lcom/locojoy/sdk/GameSDK;->gameSdkLog(Ljava/lang/String;)V

    .line 366
    new-instance v0, Ljava/util/HashMap;

    invoke-direct {v0}, Ljava/util/HashMap;-><init>()V

    const-string v1, "funName"

    .line 367
    invoke-interface {v0, v1, p0}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    const-string p0, "funParam"

    .line 368
    invoke-interface {v0, p0, p1}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    const/16 p0, 0xd

    .line 369
    invoke-static {p0, v0}, Lcom/locojoy/sdk/GameSDK;->handlerWithData(ILjava/util/Map;)V

    return-void
.end method

.method public static enterGameStat(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)V
    .locals 2

    .line 322
    new-instance v0, Ljava/lang/StringBuilder;

    const-string v1, "enterGameStat roleId="

    invoke-direct {v0, v1}, Ljava/lang/StringBuilder;-><init>(Ljava/lang/String;)V

    invoke-virtual {v0, p0}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    const-string v1, " roleName="

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    const-string v1, " roleLevel="

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    const-string v1, " serverId="

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p3}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    const-string v1, " serverName="

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p4}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    const-string v1, " roleTime="

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p5}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    const-string v1, " roleBalance="

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p6}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    const-string v1, " roleUpTime="

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p7}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object v0

    invoke-static {v0}, Lcom/locojoy/sdk/GameSDK;->gameSdkLog(Ljava/lang/String;)V

    .line 324
    new-instance v0, Ljava/util/HashMap;

    invoke-direct {v0}, Ljava/util/HashMap;-><init>()V

    .line 325
    sget-object v1, Lcom/locojoy/core/GameMap;->ROLE_ID:Ljava/lang/String;

    invoke-interface {v0, v1, p0}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 326
    sget-object p0, Lcom/locojoy/core/GameMap;->ROLE_NAME:Ljava/lang/String;

    invoke-interface {v0, p0, p1}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 327
    sget-object p0, Lcom/locojoy/core/GameMap;->ROLE_LEVEL:Ljava/lang/String;

    invoke-interface {v0, p0, p2}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 328
    sget-object p0, Lcom/locojoy/core/GameMap;->SERVER_ID:Ljava/lang/String;

    invoke-interface {v0, p0, p3}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 329
    sget-object p0, Lcom/locojoy/core/GameMap;->SERVER_NAME:Ljava/lang/String;

    invoke-interface {v0, p0, p4}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 330
    sget-object p0, Lcom/locojoy/core/GameMap;->ROLE_TIME:Ljava/lang/String;

    invoke-interface {v0, p0, p5}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 331
    sget-object p0, Lcom/locojoy/core/GameMap;->ROLE_BALANCE:Ljava/lang/String;

    invoke-interface {v0, p0, p6}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 332
    sget-object p0, Lcom/locojoy/core/GameMap;->ROLE_UP_TIME:Ljava/lang/String;

    invoke-interface {v0, p0, p7}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    const/4 p0, 0x7

    .line 333
    invoke-static {p0, v0}, Lcom/locojoy/sdk/GameSDK;->handlerWithData(ILjava/util/Map;)V

    return-void
.end method

.method public static enterPlatform()V
    .locals 2

    const-string v0, "enterPlatform"

    .line 280
    invoke-static {v0}, Lcom/locojoy/sdk/GameSDK;->gameSdkLog(Ljava/lang/String;)V

    .line 281
    sget-object v0, Lcom/locojoy/sdk/GameSDK;->handler:Landroid/os/Handler;

    const/16 v1, 0x9

    invoke-virtual {v0, v1}, Landroid/os/Handler;->sendEmptyMessage(I)Z

    return-void
.end method

.method public static exit()V
    .locals 2

    .line 352
    sget-object v0, Lcom/locojoy/sdk/GameSDK;->handler:Landroid/os/Handler;

    const/4 v1, 0x5

    invoke-virtual {v0, v1}, Landroid/os/Handler;->sendEmptyMessage(I)Z

    return-void
.end method

.method public static gameSdkLog(Ljava/lang/String;)V
    .locals 2

    .line 428
    new-instance v0, Ljava/lang/StringBuilder;

    const-string v1, "GameSDK "

    invoke-direct {v0, v1}, Ljava/lang/StringBuilder;-><init>(Ljava/lang/String;)V

    invoke-virtual {v0, p0}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object p0

    invoke-static {p0}, Lcom/locojoy/core/utils/UtilsKt;->locojoyLog(Ljava/lang/String;)V

    return-void
.end method

.method public static getInstallPackageNames()Ljava/lang/String;
    .locals 3

    .line 242
    sget-object v0, Lcom/locojoy/sdk/GameSDK;->localActivity:Landroid/app/Activity;

    invoke-virtual {v0}, Landroid/app/Activity;->getPackageManager()Landroid/content/pm/PackageManager;

    move-result-object v0

    const/4 v1, 0x0

    .line 244
    invoke-virtual {v0, v1}, Landroid/content/pm/PackageManager;->getInstalledApplications(I)Ljava/util/List;

    move-result-object v0

    .line 246
    new-instance v1, Ljava/lang/StringBuilder;

    invoke-direct {v1}, Ljava/lang/StringBuilder;-><init>()V

    .line 249
    invoke-interface {v0}, Ljava/util/List;->iterator()Ljava/util/Iterator;

    move-result-object v0

    :goto_0
    invoke-interface {v0}, Ljava/util/Iterator;->hasNext()Z

    move-result v2

    if-eqz v2, :cond_0

    invoke-interface {v0}, Ljava/util/Iterator;->next()Ljava/lang/Object;

    move-result-object v2

    check-cast v2, Landroid/content/pm/ApplicationInfo;

    .line 250
    iget-object v2, v2, Landroid/content/pm/ApplicationInfo;->packageName:Ljava/lang/String;

    .line 252
    invoke-virtual {v1, v2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    const-string v2, ";\n"

    invoke-virtual {v1, v2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    goto :goto_0

    .line 254
    :cond_0
    new-instance v0, Ljava/lang/StringBuilder;

    const-string v2, "\u5f53\u524d\u624b\u673a\u5b89\u88c5\u76ee\u5f55\uff1a"

    invoke-direct {v0, v2}, Ljava/lang/StringBuilder;-><init>(Ljava/lang/String;)V

    invoke-virtual {v1}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object v2

    invoke-virtual {v0, v2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object v0

    invoke-static {v0}, Lcom/locojoy/sdk/GameSDK;->gameSdkLog(Ljava/lang/String;)V

    .line 255
    invoke-virtual {v1}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object v0

    return-object v0
.end method

.method public static getTime()J
    .locals 5

    .line 234
    invoke-static {}, Landroid/os/SystemClock;->elapsedRealtime()J

    move-result-wide v0

    const/4 v2, 0x1

    new-array v2, v2, [Ljava/lang/Object;

    const/4 v3, 0x0

    .line 235
    invoke-static {v0, v1}, Ljava/lang/Long;->valueOf(J)Ljava/lang/Long;

    move-result-object v4

    aput-object v4, v2, v3

    const-string v3, "%d"

    invoke-static {v3, v2}, Ljava/lang/String;->format(Ljava/lang/String;[Ljava/lang/Object;)Ljava/lang/String;

    move-result-object v2

    .line 236
    new-instance v3, Ljava/lang/StringBuilder;

    const-string v4, "\u5f53\u524d\u65f6\u95f4\uff08\u79d2\uff09:"

    invoke-direct {v3, v4}, Ljava/lang/StringBuilder;-><init>(Ljava/lang/String;)V

    invoke-virtual {v3, v2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v3}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object v2

    invoke-static {v2}, Lcom/locojoy/sdk/GameSDK;->gameSdkLog(Ljava/lang/String;)V

    return-wide v0
.end method

.method private static handlerWithData(ILjava/util/Map;)V
    .locals 1
    .annotation system Ldalvik/annotation/Signature;
        value = {
            "(I",
            "Ljava/util/Map<",
            "Ljava/lang/String;",
            "Ljava/lang/String;",
            ">;)V"
        }
    .end annotation

    .line 373
    invoke-static {}, Landroid/os/Message;->obtain()Landroid/os/Message;

    move-result-object v0

    .line 374
    iput p0, v0, Landroid/os/Message;->what:I

    .line 375
    new-instance p0, Lcom/locojoy/sdk/GameSDK$MapData;

    invoke-direct {p0, p1}, Lcom/locojoy/sdk/GameSDK$MapData;-><init>(Ljava/util/Map;)V

    iput-object p0, v0, Landroid/os/Message;->obj:Ljava/lang/Object;

    .line 376
    sget-object p0, Lcom/locojoy/sdk/GameSDK;->handler:Landroid/os/Handler;

    invoke-virtual {p0, v0}, Landroid/os/Handler;->sendMessage(Landroid/os/Message;)Z

    return-void
.end method

.method public static hideToolBar()V
    .locals 1

    const-string v0, "hideToolBar"

    .line 205
    invoke-static {v0}, Lcom/locojoy/sdk/GameSDK;->gameSdkLog(Ljava/lang/String;)V

    return-void
.end method

.method public static init()V
    .locals 3

    const/4 v0, 0x1

    invoke-static {v0}, Lcom/locojoy/sdk/GameSDK;->access$102(Z)Z

    const-string v0, "SDKCallBack"

    const-string v1, "initCb"

    const-string v2, "1"

    invoke-static {v0, v1, v2}, Lcom/unity3d/player/UnityPlayer;->UnitySendMessage(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)V

    return-void
.end method

.method public static isEnterPlatform()I
    .locals 1

    const-string v0, "isEnterPlatform"

    .line 228
    invoke-static {v0}, Lcom/locojoy/sdk/GameSDK;->gameSdkLog(Ljava/lang/String;)V

    const/4 v0, 0x1

    return v0
.end method

.method public static login()V
    .locals 7

    const-string v0, "uid"

    const-string v1, "mt2crack"

    invoke-static {v0, v1}, Lcom/locojoy/sdk/CrackConfig;->get(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;

    move-result-object v0

    const-string v1, "session"

    const-string v2, "0"

    invoke-static {v1, v2}, Lcom/locojoy/sdk/CrackConfig;->get(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;

    move-result-object v1

    const-string v2, "channel"

    const-string v3, "206700700"

    invoke-static {v2, v3}, Lcom/locojoy/sdk/CrackConfig;->get(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;

    move-result-object v2

    const/4 v3, 0x1

    invoke-static {v3}, Lcom/locojoy/sdk/GameSDK;->access$202(Z)Z

    new-instance v3, Ljava/lang/StringBuilder;

    invoke-direct {v3}, Ljava/lang/StringBuilder;-><init>()V

    const-string v4, "1 "

    invoke-virtual {v3, v4}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v3, v2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v3, v4}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v3, v0}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v3, v4}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v3, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v3}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object v3

    const-string v4, "SDKCallBack"

    const-string v5, "loginCb"

    invoke-static {v4, v5, v3}, Lcom/unity3d/player/UnityPlayer;->UnitySendMessage(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)V

    return-void
.end method

.method public static logout()V
    .locals 2

    const-string v0, "logout"

    .line 269
    invoke-static {v0}, Lcom/locojoy/sdk/GameSDK;->gameSdkLog(Ljava/lang/String;)V

    const/4 v0, 0x0

    .line 270
    sput-boolean v0, Lcom/locojoy/sdk/GameSDK;->isLogin:Z

    .line 271
    sget-object v0, Lcom/locojoy/sdk/GameSDK;->handler:Landroid/os/Handler;

    const/4 v1, 0x3

    invoke-virtual {v0, v1}, Landroid/os/Handler;->sendEmptyMessage(I)Z

    return-void
.end method

.method public static onActivityResult(IILandroid/content/Intent;)V
    .locals 1

    .line 382
    sget-object v0, Lcom/locojoy/sdk/GameSDK;->locojoySDK:Lcom/locojoy/connector/LocojoyConnector;

    invoke-virtual {v0, p0, p1, p2}, Lcom/locojoy/connector/LocojoyConnector;->onActivityResult(IILandroid/content/Intent;)V

    return-void
.end method

.method public static onCreate(Landroid/app/Activity;Landroid/os/Bundle;)V
    .locals 2

    .line 386
    sput-object p0, Lcom/locojoy/sdk/GameSDK;->localActivity:Landroid/app/Activity;

    .line 387
    new-instance v0, Lcom/locojoy/connector/LocojoyConnector;

    new-instance v1, Lcom/locojoy/sdk/GameSDK$SdkCallback;

    invoke-direct {v1}, Lcom/locojoy/sdk/GameSDK$SdkCallback;-><init>()V

    invoke-direct {v0, p0, v1}, Lcom/locojoy/connector/LocojoyConnector;-><init>(Landroid/app/Activity;Lcom/locojoy/connector/base/ConnectorListener;)V

    sput-object v0, Lcom/locojoy/sdk/GameSDK;->locojoySDK:Lcom/locojoy/connector/LocojoyConnector;

    .line 388
    invoke-virtual {v0, p1}, Lcom/locojoy/connector/LocojoyConnector;->onCreate(Landroid/os/Bundle;)V

    return-void
.end method

.method public static onDestroy()V
    .locals 1

    .line 424
    sget-object v0, Lcom/locojoy/sdk/GameSDK;->locojoySDK:Lcom/locojoy/connector/LocojoyConnector;

    invoke-virtual {v0}, Lcom/locojoy/connector/LocojoyConnector;->onDestroy()V

    return-void
.end method

.method public static onNewIntent(Landroid/content/Intent;)V
    .locals 1

    .line 400
    sget-object v0, Lcom/locojoy/sdk/GameSDK;->locojoySDK:Lcom/locojoy/connector/LocojoyConnector;

    invoke-virtual {v0, p0}, Lcom/locojoy/connector/LocojoyConnector;->onNewIntent(Landroid/content/Intent;)V

    return-void
.end method

.method public static onPause()V
    .locals 1

    .line 408
    sget-object v0, Lcom/locojoy/sdk/GameSDK;->locojoySDK:Lcom/locojoy/connector/LocojoyConnector;

    invoke-virtual {v0}, Lcom/locojoy/connector/LocojoyConnector;->onPause()V

    return-void
.end method

.method public static onRequestPermissionsResult(I[Ljava/lang/String;[I)V
    .locals 1

    .line 392
    sget-object v0, Lcom/locojoy/sdk/GameSDK;->locojoySDK:Lcom/locojoy/connector/LocojoyConnector;

    invoke-virtual {v0, p0, p1, p2}, Lcom/locojoy/connector/LocojoyConnector;->onRequestPermissionsResult(I[Ljava/lang/String;[I)V

    return-void
.end method

.method public static onRestart()V
    .locals 1

    .line 420
    sget-object v0, Lcom/locojoy/sdk/GameSDK;->locojoySDK:Lcom/locojoy/connector/LocojoyConnector;

    invoke-virtual {v0}, Lcom/locojoy/connector/LocojoyConnector;->onRestart()V

    return-void
.end method

.method public static onResume()V
    .locals 1

    .line 404
    sget-object v0, Lcom/locojoy/sdk/GameSDK;->locojoySDK:Lcom/locojoy/connector/LocojoyConnector;

    invoke-virtual {v0}, Lcom/locojoy/connector/LocojoyConnector;->onResume()V

    return-void
.end method

.method public static onSaveInstanceState(Landroid/os/Bundle;)V
    .locals 1

    .line 396
    sget-object v0, Lcom/locojoy/sdk/GameSDK;->locojoySDK:Lcom/locojoy/connector/LocojoyConnector;

    invoke-virtual {v0, p0}, Lcom/locojoy/connector/LocojoyConnector;->onSaveInstanceState(Landroid/os/Bundle;)V

    return-void
.end method

.method public static onStart()V
    .locals 1

    .line 412
    sget-object v0, Lcom/locojoy/sdk/GameSDK;->locojoySDK:Lcom/locojoy/connector/LocojoyConnector;

    invoke-virtual {v0}, Lcom/locojoy/connector/LocojoyConnector;->onStart()V

    return-void
.end method

.method public static onStop()V
    .locals 1

    .line 416
    sget-object v0, Lcom/locojoy/sdk/GameSDK;->locojoySDK:Lcom/locojoy/connector/LocojoyConnector;

    invoke-virtual {v0}, Lcom/locojoy/connector/LocojoyConnector;->onStop()V

    return-void
.end method

.method public static onUserAgreed()V
    .locals 1

    const-string v0, "onUserAgreed"

    .line 193
    invoke-static {v0}, Lcom/locojoy/sdk/GameSDK;->gameSdkLog(Ljava/lang/String;)V

    return-void
.end method

.method public static otherFun(Ljava/lang/String;Ljava/lang/String;)V
    .locals 2

    .line 356
    new-instance v0, Ljava/lang/StringBuilder;

    const-string v1, "otherFun ="

    invoke-direct {v0, v1}, Ljava/lang/StringBuilder;-><init>(Ljava/lang/String;)V

    invoke-virtual {v0, p0}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    const-string v1, " param: "

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object v0

    invoke-static {v0}, Lcom/locojoy/sdk/GameSDK;->gameSdkLog(Ljava/lang/String;)V

    .line 357
    new-instance v0, Ljava/util/HashMap;

    invoke-direct {v0}, Ljava/util/HashMap;-><init>()V

    .line 358
    sget-object v1, Lcom/locojoy/core/GameMap;->Other_Fun_Name:Ljava/lang/String;

    invoke-interface {v0, v1, p0}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 359
    sget-object p0, Lcom/locojoy/core/GameMap;->Other_Fun_Param:Ljava/lang/String;

    invoke-interface {v0, p0, p1}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    const/16 p0, 0xc

    .line 360
    invoke-static {p0, v0}, Lcom/locojoy/sdk/GameSDK;->handlerWithData(ILjava/util/Map;)V

    return-void
.end method

.method public static pay(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;IIILjava/lang/String;Ljava/lang/String;IILjava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)V
    .locals 2

    .line 286
    new-instance v0, Ljava/lang/StringBuilder;

    const-string v1, "pay pid="

    invoke-direct {v0, v1}, Ljava/lang/StringBuilder;-><init>(Ljava/lang/String;)V

    invoke-virtual {v0, p0}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    const-string v1, " pname="

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    const-string v1, " pdesc="

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    const-string v1, " pprice="

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p3}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;

    const-string v1, " pcount="

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p4}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;

    const-string v1, " prate="

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p5}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;

    const-string v1, " uid="

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p6}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    const-string v1, " uname="

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p7}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    const-string v1, " ulevel="

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p8}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;

    const-string v1, " ubalance="

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p9}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;

    const-string v1, " serverId="

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p10}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    const-string v1, " serverName="

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p11}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    const-string v1, " ext="

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p12}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    const-string v1, " createTime="

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p13}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object v0

    invoke-static {v0}, Lcom/locojoy/sdk/GameSDK;->gameSdkLog(Ljava/lang/String;)V

    .line 288
    new-instance v0, Ljava/util/HashMap;

    invoke-direct {v0}, Ljava/util/HashMap;-><init>()V

    .line 289
    sget-object v1, Lcom/locojoy/core/GameMap;->PRODUCT_ID:Ljava/lang/String;

    invoke-interface {v0, v1, p0}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 290
    sget-object p0, Lcom/locojoy/core/GameMap;->PRODUCT_NAME:Ljava/lang/String;

    invoke-interface {v0, p0, p1}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 291
    sget-object p0, Lcom/locojoy/core/GameMap;->PRODUCT_DESC:Ljava/lang/String;

    invoke-interface {v0, p0, p2}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 292
    sget-object p0, Lcom/locojoy/core/GameMap;->PRODUCT_PRICE:Ljava/lang/String;

    new-instance p1, Ljava/lang/StringBuilder;

    invoke-direct {p1}, Ljava/lang/StringBuilder;-><init>()V

    mul-int/lit8 p3, p3, 0x64

    invoke-virtual {p1, p3}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;

    const-string p2, ""

    invoke-virtual {p1, p2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {p1}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object p1

    invoke-interface {v0, p0, p1}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 293
    sget-object p0, Lcom/locojoy/core/GameMap;->PRODUCT_COUNT:Ljava/lang/String;

    new-instance p1, Ljava/lang/StringBuilder;

    invoke-direct {p1}, Ljava/lang/StringBuilder;-><init>()V

    invoke-virtual {p1, p4}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;

    invoke-virtual {p1, p2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {p1}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object p1

    invoke-interface {v0, p0, p1}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 294
    sget-object p0, Lcom/locojoy/core/GameMap;->PRODUCT_RATE:Ljava/lang/String;

    new-instance p1, Ljava/lang/StringBuilder;

    invoke-direct {p1}, Ljava/lang/StringBuilder;-><init>()V

    invoke-virtual {p1, p5}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;

    invoke-virtual {p1, p2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {p1}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object p1

    invoke-interface {v0, p0, p1}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 295
    sget-object p0, Lcom/locojoy/core/GameMap;->ROLE_ID:Ljava/lang/String;

    invoke-interface {v0, p0, p6}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 296
    sget-object p0, Lcom/locojoy/core/GameMap;->ROLE_NAME:Ljava/lang/String;

    invoke-interface {v0, p0, p7}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 297
    sget-object p0, Lcom/locojoy/core/GameMap;->ROLE_GRADE:Ljava/lang/String;

    new-instance p1, Ljava/lang/StringBuilder;

    invoke-direct {p1}, Ljava/lang/StringBuilder;-><init>()V

    invoke-virtual {p1, p8}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;

    invoke-virtual {p1, p2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {p1}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object p1

    invoke-interface {v0, p0, p1}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 298
    sget-object p0, Lcom/locojoy/core/GameMap;->ROLE_BALANCE:Ljava/lang/String;

    new-instance p1, Ljava/lang/StringBuilder;

    invoke-direct {p1}, Ljava/lang/StringBuilder;-><init>()V

    invoke-virtual {p1, p9}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;

    invoke-virtual {p1, p2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {p1}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object p1

    invoke-interface {v0, p0, p1}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 299
    sget-object p0, Lcom/locojoy/core/GameMap;->SERVER_ID:Ljava/lang/String;

    invoke-interface {v0, p0, p10}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 300
    sget-object p0, Lcom/locojoy/core/GameMap;->SERVER_NAME:Ljava/lang/String;

    invoke-interface {v0, p0, p11}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 301
    sget-object p0, Lcom/locojoy/core/GameMap;->EXT:Ljava/lang/String;

    invoke-interface {v0, p0, p12}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 302
    sget-object p0, Lcom/locojoy/core/GameMap;->ROLE_TIME:Ljava/lang/String;

    invoke-interface {v0, p0, p13}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    const/4 p0, 0x4

    .line 303
    invoke-static {p0, v0}, Lcom/locojoy/sdk/GameSDK;->handlerWithData(ILjava/util/Map;)V

    return-void
.end method

.method public static recordRoleInf(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)V
    .locals 2

    .line 337
    new-instance v0, Ljava/lang/StringBuilder;

    const-string v1, "recordRoleInf roleId="

    invoke-direct {v0, v1}, Ljava/lang/StringBuilder;-><init>(Ljava/lang/String;)V

    invoke-virtual {v0, p0}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    const-string v1, " roleName="

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    const-string v1, " roleLevel="

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    const-string v1, " serverId="

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p3}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    const-string v1, " serverName="

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p4}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    const-string v1, " roleTime="

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p5}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    const-string v1, " roleBalance="

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p6}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    const-string v1, " roleUpTime="

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0, p7}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object v0

    invoke-static {v0}, Lcom/locojoy/sdk/GameSDK;->gameSdkLog(Ljava/lang/String;)V

    .line 339
    new-instance v0, Ljava/util/HashMap;

    invoke-direct {v0}, Ljava/util/HashMap;-><init>()V

    .line 340
    sget-object v1, Lcom/locojoy/core/GameMap;->ROLE_ID:Ljava/lang/String;

    invoke-interface {v0, v1, p0}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 341
    sget-object p0, Lcom/locojoy/core/GameMap;->ROLE_NAME:Ljava/lang/String;

    invoke-interface {v0, p0, p1}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 342
    sget-object p0, Lcom/locojoy/core/GameMap;->ROLE_LEVEL:Ljava/lang/String;

    invoke-interface {v0, p0, p2}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 343
    sget-object p0, Lcom/locojoy/core/GameMap;->SERVER_ID:Ljava/lang/String;

    invoke-interface {v0, p0, p3}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 344
    sget-object p0, Lcom/locojoy/core/GameMap;->SERVER_NAME:Ljava/lang/String;

    invoke-interface {v0, p0, p4}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 345
    sget-object p0, Lcom/locojoy/core/GameMap;->ROLE_TIME:Ljava/lang/String;

    invoke-interface {v0, p0, p5}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 346
    sget-object p0, Lcom/locojoy/core/GameMap;->ROLE_BALANCE:Ljava/lang/String;

    invoke-interface {v0, p0, p6}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    .line 347
    sget-object p0, Lcom/locojoy/core/GameMap;->ROLE_UP_TIME:Ljava/lang/String;

    invoke-interface {v0, p0, p7}, Ljava/util/Map;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;

    const/16 p0, 0x8

    .line 348
    invoke-static {p0, v0}, Lcom/locojoy/sdk/GameSDK;->handlerWithData(ILjava/util/Map;)V

    return-void
.end method

.method public static replacementOrder()V
    .locals 1

    const-string v0, "replacementOrder"

    .line 209
    invoke-static {v0}, Lcom/locojoy/sdk/GameSDK;->gameSdkLog(Ljava/lang/String;)V

    return-void
.end method

.method public static requestPermission()V
    .locals 1

    const-string v0, "requestPermission"

    .line 197
    invoke-static {v0}, Lcom/locojoy/sdk/GameSDK;->gameSdkLog(Ljava/lang/String;)V

    return-void
.end method

.method public static showToolBar(I)V
    .locals 0

    const-string p0, "showToolBar"

    .line 201
    invoke-static {p0}, Lcom/locojoy/sdk/GameSDK;->gameSdkLog(Ljava/lang/String;)V

    return-void
.end method

.method public static showUserAgreement()V
    .locals 2

    const-string v0, "showUserAgreement"

    .line 275
    invoke-static {v0}, Lcom/locojoy/sdk/GameSDK;->gameSdkLog(Ljava/lang/String;)V

    .line 276
    sget-object v0, Lcom/locojoy/sdk/GameSDK;->handler:Landroid/os/Handler;

    const/16 v1, 0xa

    invoke-virtual {v0, v1}, Landroid/os/Handler;->sendEmptyMessage(I)Z

    return-void
.end method

.method public static switchAccount()V
    .locals 2

    const-string v0, "switchAccount"

    .line 213
    invoke-static {v0}, Lcom/locojoy/sdk/GameSDK;->gameSdkLog(Ljava/lang/String;)V

    .line 214
    sget-object v0, Lcom/locojoy/sdk/GameSDK;->handler:Landroid/os/Handler;

    const/16 v1, 0xb

    invoke-virtual {v0, v1}, Landroid/os/Handler;->sendEmptyMessage(I)Z

    return-void
.end method

.method public static wxLogin()V
    .locals 2

    const-string v0, "wxLogin"

    .line 264
    invoke-static {v0}, Lcom/locojoy/sdk/GameSDK;->gameSdkLog(Ljava/lang/String;)V

    .line 265
    sget-object v0, Lcom/locojoy/sdk/GameSDK;->handler:Landroid/os/Handler;

    const/4 v1, 0x2

    invoke-virtual {v0, v1}, Landroid/os/Handler;->sendEmptyMessage(I)Z

    return-void
.end method
