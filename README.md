# 架构怎么选：普通话精讲第二版

四十二个短课，跟着一笔订单，讲清系统怎样分工、什么条件下值得拆开。

本次：**31 集按已审分镜重新编码，11 集原样复用已核实的基线成片。**
复用不是重新渲染。复用片和原检查报告的六份交付文件均与基线逐字节相同；新编码片逐集重新执行完整解码、采样时钟和字幕检查。
两类都没有被冒称真人逐句试听。

## 42 课

| 课号 | 课名 / 成片 | 时长 | 本次处理 | 图文 / 字幕 |
| --- | --- | --- | --- | --- |
| 01 | [架构选型，先看什么最难改](videos/ch01-methodology/ch01-methodology.mp4) | 1:30 | 重绘编码 | [图文](chapters/ch01-methodology.md) / [字幕](videos/ch01-methodology/ch01-methodology.srt) |
| 02.01 | [买鼠标和显示器，为什么只扣一半不行](videos/ch02-01-monolith/ch02-01-monolith.mp4) | 1:36 | 基线复用 | [图文](chapters/ch02-01-monolith.md) / [字幕](videos/ch02-01-monolith/ch02-01-monolith.srt) |
| 02.02 | [满减规则，放在哪一层才不必写两遍](videos/ch02-02-layered/ch02-02-layered.mp4) | 1:32 | 重绘编码 | [图文](chapters/ch02-02-layered.md) / [字幕](videos/ch02-02-layered/ch02-02-layered.srt) |
| 02.03 | [不拆服务，也能让库存自己说了算](videos/ch02-03-modular-monolith/ch02-03-modular-monolith.mp4) | 1:33 | 重绘编码 | [图文](chapters/ch02-03-modular-monolith.md) / [字幕](videos/ch02-03-modular-monolith/ch02-03-modular-monolith.srt) |
| 02.04 | [换了数据库，满减还该是同一个数](videos/ch02-04-hexagonal-clean/ch02-04-hexagonal-clean.mp4) | 1:30 | 重绘编码 | [图文](chapters/ch02-04-hexagonal-clean.md) / [字幕](videos/ch02-04-hexagonal-clean/ch02-04-hexagonal-clean.srt) |
| 02.05 | [老库存系统怎么听懂一笔新订单？](videos/ch02-05-soa-esb/ch02-05-soa-esb.mp4) | 2:11 | 重绘编码 | [图文](chapters/ch02-05-soa-esb.md) / [字幕](videos/ch02-05-soa-esb/ch02-05-soa-esb.srt) |
| 02.06 | [库存说慢了两秒，订单到底成没成](videos/ch02-06-microservices/ch02-06-microservices.mp4) | 1:35 | 重绘编码 | [图文](chapters/ch02-06-microservices.md) / [字幕](videos/ch02-06-microservices/ch02-06-microservices.srt) |
| 02.07 | [订单建好了，这条消息该发给谁？](videos/ch02-07-event-driven/ch02-07-event-driven.mp4) | 1:30 | 重绘编码 | [图文](chapters/ch02-07-event-driven.md) / [字幕](videos/ch02-07-event-driven/ch02-07-event-driven.srt) |
| 02.08 | [一笔订单，为什么有时要留两种账](videos/ch02-08-cqrs-event-sourcing/ch02-08-cqrs-event-sourcing.mp4) | 1:35 | 基线复用 | [图文](chapters/ch02-08-cqrs-event-sourcing.md) / [字幕](videos/ch02-08-cqrs-event-sourcing/ch02-08-cqrs-event-sourcing.srt) |
| 02.09 | [每天只跑半分钟，值得养一台机器吗？](videos/ch02-09-serverless/ch02-09-serverless.mp4) | 1:31 | 重绘编码 | [图文](chapters/ch02-09-serverless.md) / [字幕](videos/ch02-09-serverless/ch02-09-serverless.srt) |
| 02.10 | [先拆搜索，还是把商城推倒重来？](videos/ch02-10-evolution/ch02-10-evolution.mp4) | 1:29 | 重绘编码 | [图文](chapters/ch02-10-evolution.md) / [字幕](videos/ch02-10-evolution/ch02-10-evolution.srt) |
| 02.11 | [微服务、分层、消息队列，真是三选一吗？](videos/ch02-11-decision-tree/ch02-11-decision-tree.mp4) | 1:27 | 重绘编码 | [图文](chapters/ch02-11-decision-tree.md) / [字幕](videos/ch02-11-decision-tree/ch02-11-decision-tree.srt) |
| 03.01 | [只想测一下打折，为什么顾客收到了短信？](videos/ch03-01-cohesion-coupling/ch03-01-cohesion-coupling.mp4) | 1:28 | 重绘编码 | [图文](chapters/ch03-01-cohesion-coupling.md) / [字幕](videos/ch03-01-cohesion-coupling/ch03-01-cohesion-coupling.srt) |
| 03.02 | [SOLID：五条原则各自替谁省事？](videos/ch03-02-solid/ch03-02-solid.mp4) | 1:37 | 重绘编码 | [图文](chapters/ch03-02-solid.md) / [字幕](videos/ch03-02-solid/ch03-02-solid.srt) |
| 03.03 | [八种设计模式，不从八个定义背起](videos/ch03-03-design-patterns/ch03-03-design-patterns.mp4) | 1:41 | 重绘编码 | [图文](chapters/ch03-03-design-patterns.md) / [字幕](videos/ch03-03-design-patterns/ch03-03-design-patterns.srt) |
| 03.04 | [运费只有两种，值得写五个类吗？](videos/ch03-04-when-to-use-patterns/ch03-04-when-to-use-patterns.mp4) | 1:25 | 基线复用 | [图文](chapters/ch03-04-when-to-use-patterns.md) / [字幕](videos/ch03-04-when-to-use-patterns/ch03-04-when-to-use-patterns.srt) |
| 03.05 | [钱已经付了，为什么还能往单里加赠品？](videos/ch03-05-ddd-tactical/ch03-05-ddd-tactical.mp4) | 1:39 | 重绘编码 | [图文](chapters/ch03-05-ddd-tactical.md) / [字幕](videos/ch03-05-ddd-tactical/ch03-05-ddd-tactical.srt) |
| 03.06 | [两行各买六十支笔，为什么整单不能过？](videos/ch03-06-module-layers/ch03-06-module-layers.mp4) | 1:31 | 重绘编码 | [图文](chapters/ch03-06-module-layers.md) / [字幕](videos/ch03-06-module-layers/ch03-06-module-layers.srt) |
| 03.07 | [下次改需求，从哪个结开始解？](videos/ch03-07-decision-tree/ch03-07-decision-tree.mp4) | 1:36 | 重绘编码 | [图文](chapters/ch03-07-decision-tree.md) / [字幕](videos/ch03-07-decision-tree/ch03-07-decision-tree.srt) |
| 04.01 | [同一件商品，要翻几次账本？](videos/ch04-01-redis/ch04-01-redis.mp4) | 1:41 | 重绘编码 | [图文](chapters/ch04-01-redis.md) / [字幕](videos/ch04-01-redis/ch04-01-redis.srt) |
| 04.02 | [订单已成，短信还没发](videos/ch04-02-kafka/ch04-02-kafka.mp4) | 1:51 | 重绘编码 | [图文](chapters/ch04-02-kafka.md) / [字幕](videos/ch04-02-kafka/ch04-02-kafka.srt) |
| 04.03 | [一条付款消息应该送到哪儿？](videos/ch04-03-rabbitmq-rocketmq/ch04-03-rabbitmq-rocketmq.mp4) | 1:51 | 重绘编码 | [图文](chapters/ch04-03-rabbitmq-rocketmq.md) / [字幕](videos/ch04-03-rabbitmq-rocketmq/ch04-03-rabbitmq-rocketmq.srt) |
| 04.04 | [最后一件货，怎样只卖一次？](videos/ch04-04-mysql-postgresql/ch04-04-mysql-postgresql.mp4) | 1:45 | 重绘编码 | [图文](chapters/ch04-04-mysql-postgresql.md) / [字幕](videos/ch04-04-mysql-postgresql/ch04-04-mysql-postgresql.srt) |
| 04.05 | [店里明明有降噪耳机，为什么搜不到？](videos/ch04-05-elasticsearch/ch04-05-elasticsearch.mp4) | 1:42 | 基线复用 | [图文](chapters/ch04-05-elasticsearch.md) / [字幕](videos/ch04-05-elasticsearch/ch04-05-elasticsearch.srt) |
| 04.06 | [一张商品详情页，该装进几个档案袋？](videos/ch04-06-mongodb/ch04-06-mongodb.mp4) | 1:49 | 重绘编码 | [图文](chapters/ch04-06-mongodb.md) / [字幕](videos/ch04-06-mongodb/ch04-06-mongodb.srt) |
| 04.07 | [查一笔订单，要进几道门？](videos/ch04-07-nginx-gateway/ch04-07-nginx-gateway.mp4) | 1:50 | 重绘编码 | [图文](chapters/ch04-07-nginx-gateway.md) / [字幕](videos/ch04-07-nginx-gateway/ch04-07-nginx-gateway.srt) |
| 04.08 | [库存服务搬家，谁来更新通讯录？](videos/ch04-08-nacos-consul/ch04-08-nacos-consul.mp4) | 1:50 | 重绘编码 | [图文](chapters/ch04-08-nacos-consul.md) / [字幕](videos/ch04-08-nacos-consul/ch04-08-nacos-consul.srt) |
| 04.09 | [程序能跑，离能接客还差哪一步？](videos/ch04-09-docker-kubernetes/ch04-09-docker-kubernetes.mp4) | 1:44 | 基线复用 | [图文](chapters/ch04-09-docker-kubernetes.md) / [字幕](videos/ch04-09-docker-kubernetes/ch04-09-docker-kubernetes.srt) |
| 04.10 | [“下单很慢”，到底哪一步慢？](videos/ch04-10-observability/ch04-10-observability.mp4) | 1:51 | 重绘编码 | [图文](chapters/ch04-10-observability.md) / [字幕](videos/ch04-10-observability/ch04-10-observability.srt) |
| 04.11 | [有人说“该上缓存了”，先问哪一句？](videos/ch04-11-tool-selection/ch04-11-tool-selection.mp4) | 1:48 | 基线复用 | [图文](chapters/ch04-11-tool-selection.md) / [字幕](videos/ch04-11-tool-selection/ch04-11-tool-selection.srt) |
| 05.01 | [隔壁电话断了，最后一份菜还敢不敢卖？](videos/ch05-01-cap-base/ch05-01-cap-base.mp4) | 1:54 | 重绘编码 | [图文](chapters/ch05-01-cap-base.md) / [字幕](videos/ch05-01-cap-base/ch05-01-cap-base.srt) |
| 05.02 | [账本改了，黑板为什么还写着旧价？](videos/ch05-02-cache-consistency/ch05-02-cache-consistency.mp4) | 1:42 | 基线复用 | [图文](chapters/ch05-02-cache-consistency.md) / [字幕](videos/ch05-02-cache-consistency/ch05-02-cache-consistency.srt) |
| 05.03 | [顾客只按了一次，为什么会有两张订单？](videos/ch05-03-idempotency/ch05-03-idempotency.mp4) | 1:48 | 基线复用 | [图文](chapters/ch05-03-idempotency.md) / [字幕](videos/ch05-03-idempotency/ch05-03-idempotency.srt) |
| 05.04 | [钱扣了，运单却没建成，谁来收尾？](videos/ch05-04-distributed-transactions/ch05-04-distributed-transactions.mp4) | 1:57 | 重绘编码 | [图文](chapters/ch05-04-distributed-transactions.md) / [字幕](videos/ch05-04-distributed-transactions/ch05-04-distributed-transactions.srt) |
| 05.05 | [为什么推荐区变慢，连下单都进不去？](videos/ch05-05-rate-limit-circuit-breaker/ch05-05-rate-limit-circuit-breaker.mp4) | 1:44 | 基线复用 | [图文](chapters/ch05-05-rate-limit-circuit-breaker.md) / [字幕](videos/ch05-05-rate-limit-circuit-breaker/ch05-05-rate-limit-circuit-breaker.srt) |
| 05.06 | [“这是哪一单”和“现在谁能改”不是一个问题](videos/ch05-06-distributed-id-lock/ch05-06-distributed-id-lock.mp4) | 2:02 | 重绘编码 | [图文](chapters/ch05-06-distributed-id-lock.md) / [字幕](videos/ch05-06-distributed-id-lock/ch05-06-distributed-id-lock.srt) |
| 06.01 | [小店第一天，怎么把第一单卖对？](videos/ch06-01-day-one-monolith/ch06-01-day-one-monolith.mp4) | 1:42 | 重绘编码 | [图文](chapters/ch06-01-day-one-monolith.md) / [字幕](videos/ch06-01-day-one-monolith/ch06-01-day-one-monolith.srt) |
| 06.02 | [直播卖火一副耳机，先救哪一段？](videos/ch06-02-add-redis/ch06-02-add-redis.mp4) | 1:44 | 重绘编码 | [图文](chapters/ch06-02-add-redis.md) / [字幕](videos/ch06-02-add-redis/ch06-02-add-redis.srt) |
| 06.03 | [钱已经付了，为什么还在等快递员？](videos/ch06-03-add-kafka/ch06-03-add-kafka.mp4) | 1:47 | 重绘编码 | [图文](chapters/ch06-03-add-kafka.md) / [字幕](videos/ch06-03-add-kafka/ch06-03-add-kafka.srt) |
| 06.04 | [页面已经快了，为什么还要拆服务？](videos/ch06-04-microservices/ch06-04-microservices.mp4) | 1:54 | 重绘编码 | [图文](chapters/ch06-04-microservices.md) / [字幕](videos/ch06-04-microservices/ch06-04-microservices.srt) |
| 06.05 | [开抢的一分钟，先保哪一单？](videos/ch06-05-big-sale/ch06-05-big-sale.mp4) | 1:56 | 基线复用 | [图文](chapters/ch06-05-big-sale.md) / [字幕](videos/ch06-05-big-sale/ch06-05-big-sale.srt) |
| 06.06 | [下次到底该改哪里？拿走这张判断单](videos/ch06-06-retrospective/ch06-06-retrospective.mp4) | 1:56 | 基线复用 | [图文](chapters/ch06-06-retrospective.md) / [字幕](videos/ch06-06-retrospective/ch06-06-retrospective.srt) |

## 原例、制作和来源

[逐课原例与阅读稿](COURSE.md) · [普通话与制作口径](PRODUCTION.md) · [本次图示修订说明](course/visual-changes.json)
[原版案例与 Java / Python 实作](https://github.com/tempforAI/ProjectArchitectureTutorial/tree/1f9e492ddf603499b701d7b5c8834b1b366a485a)保留，没有改原仓。
声音是 Kokoro v1.1 中文合成，不是真人录音，没有克隆个人声音，制作中不加音乐。
自动识别可以提示漏字；命中不等于声调、停顿和自然度全部正确，实际听感仍未获真人逐句验收。

字幕来自实际采样点，不按字数猜时长。GitHub 内不能直接播放时，请打开原文件或下载。

[完整文件清单和逐课来源](videos/index.json)明确记录 media_render_source、qa_measurement_source 和本次处理分类。
本次整合源提交：8fa993c8c7872fa141e62c6b463f32025addd681。
基线渲染源提交：b410b9ce02c8c9cbe4a1c61708f10bbbdff89605；基线成片提交：67dca77da4ebabd56975acae276bbfc30e6a28ee。
本次只新增一个独立 release 分支，没有改写 main。
