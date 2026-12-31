# 42 课：跟着问题选架构

这是二版的**文字和分镜目录**，不是已生成视频的数量。原来的 Java、Python 示例按课链接到了同一个固定提交。每课先讲一个业务动作，再讲背后的规矩；要做选型时，看文末的「可以怎么判断」。

## 1. 怎么做决定

- [1 架构选型，先看什么最难改](read/ch01-methodology.md)

## 2. 系统怎样分工

- [2.1 买鼠标和显示器，为什么只扣一半不行](read/ch02-01-monolith.md)
- [2.2 满减规则，放在哪一层才不必写两遍](read/ch02-02-layered.md)
- [2.3 不拆服务，也能让库存自己说了算](read/ch02-03-modular-monolith.md)
- [2.4 换了数据库，满减还该是同一个数](read/ch02-04-hexagonal-clean.md)
- [2.5 老库存系统怎么听懂一笔新订单？](read/ch02-05-soa-esb.md)
- [2.6 库存说慢了两秒，订单到底成没成](read/ch02-06-microservices.md)
- [2.7 订单建好了，这条消息该发给谁？](read/ch02-07-event-driven.md)
- [2.8 一笔订单，为什么有时要留两种账](read/ch02-08-cqrs-event-sourcing.md)
- [2.9 每天只跑半分钟，值得养一台机器吗？](read/ch02-09-serverless.md)
- [2.10 先拆搜索，还是把商城推倒重来？](read/ch02-10-evolution.md)
- [2.11 微服务、分层、消息队列，真是三选一吗？](read/ch02-11-decision-tree.md)

## 3. 模块怎么拆

- [3.1 只想测一下打折，为什么顾客收到了短信？](read/ch03-01-cohesion-coupling.md)
- [3.2 SOLID：五条原则各自替谁省事？](read/ch03-02-solid.md)
- [3.3 八种设计模式，不从八个定义背起](read/ch03-03-design-patterns.md)
- [3.4 运费只有两种，值得写五个类吗？](read/ch03-04-when-to-use-patterns.md)
- [3.5 钱已经付了，为什么还能往单里加赠品？](read/ch03-05-ddd-tactical.md)
- [3.6 两行各买六十支笔，为什么整单不能过？](read/ch03-06-module-layers.md)
- [3.7 下次改需求，从哪个结开始解？](read/ch03-07-decision-tree.md)

## 4. 工具怎么选

- [4.1 同一件商品，要翻几次账本？](read/ch04-01-redis.md)
- [4.2 订单已成，短信还没发](read/ch04-02-kafka.md)
- [4.3 一条付款消息应该送到哪儿？](read/ch04-03-rabbitmq-rocketmq.md)
- [4.4 最后一件货，怎样只卖一次？](read/ch04-04-mysql-postgresql.md)
- [4.5 店里明明有降噪耳机，为什么搜不到？](read/ch04-05-elasticsearch.md)
- [4.6 一张商品详情页，该装进几个档案袋？](read/ch04-06-mongodb.md)
- [4.7 查一笔订单，要进几道门？](read/ch04-07-nginx-gateway.md)
- [4.8 库存服务搬家，谁来更新通讯录？](read/ch04-08-nacos-consul.md)
- [4.9 程序能跑，离能接客还差哪一步？](read/ch04-09-docker-kubernetes.md)
- [4.10 “下单很慢”，到底哪一步慢？](read/ch04-10-observability.md)
- [4.11 有人说“该上缓存了”，先问哪一句？](read/ch04-11-tool-selection.md)

## 5. 多台机器怎样合作

- [5.1 隔壁电话断了，最后一份菜还敢不敢卖？](read/ch05-01-cap-base.md)
- [5.2 账本改了，黑板为什么还写着旧价？](read/ch05-02-cache-consistency.md)
- [5.3 顾客只按了一次，为什么会有两张订单？](read/ch05-03-idempotency.md)
- [5.4 钱扣了，运单却没建成，谁来收尾？](read/ch05-04-distributed-transactions.md)
- [5.5 为什么推荐区变慢，连下单都进不去？](read/ch05-05-rate-limit-circuit-breaker.md)
- [5.6 “这是哪一单”和“现在谁能改”不是一个问题](read/ch05-06-distributed-id-lock.md)

## 6. 跟一笔电商订单走到底

- [6.1 小店第一天，怎么把第一单卖对？](read/ch06-01-day-one-monolith.md)
- [6.2 直播卖火一副耳机，先救哪一段？](read/ch06-02-add-redis.md)
- [6.3 钱已经付了，为什么还在等快递员？](read/ch06-03-add-kafka.md)
- [6.4 页面已经快了，为什么还要拆服务？](read/ch06-04-microservices.md)
- [6.5 开抢的一分钟，先保哪一单？](read/ch06-05-big-sale.md)
- [6.6 下次到底该改哪里？拿走这张判断单](read/ch06-06-retrospective.md)

