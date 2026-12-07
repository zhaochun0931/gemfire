package com.mycompany.app;

import org.apache.geode.cache.EntryEvent;
import org.apache.geode.cache.InterestResultPolicy;
import org.apache.geode.cache.Region;
import org.apache.geode.cache.client.ClientCache;
import org.apache.geode.cache.client.ClientCacheFactory;
import org.apache.geode.cache.client.ClientRegionShortcut;
import org.apache.geode.cache.util.CacheListenerAdapter;

import java.util.concurrent.atomic.AtomicLong;

public class App {

    private static final AtomicLong RECEIVED_COUNT = new AtomicLong(0);

    public static void main(String[] args) throws InterruptedException {
        // 1. 新增 durable-client-id 与 durable-client-timeout，使服务端持久化追踪该订阅队列
        ClientCache cache = new ClientCacheFactory()
                .addPoolLocator("127.0.0.1", 10334)
                .addPoolLocator("127.0.0.1", 10335)
                .setPoolSubscriptionEnabled(true)
                .setPoolSubscriptionRedundancy(1)
                .setPoolReadTimeout(15000)
                .set("name", "customer-web-lab-instance")
                .set("durable-client-id", "customer-web-durable-01")
                .set("durable-client-timeout", "300")
                .create();

        // 2. 创建本地代理 Region 并挂载慢消费者监听器
        Region<String, byte[]> region = cache.<String, byte[]>createClientRegionFactory(ClientRegionShortcut.PROXY)
                .addCacheListener(new CacheListenerAdapter<String, byte[]>() {
                    @Override
                    public void afterCreate(EntryEvent<String, byte[]> event) {
                        slowConsume();
                    }

                    @Override
                    public void afterUpdate(EntryEvent<String, byte[]> event) {
                        slowConsume();
                    }
                })
                .create("ApplicationCache");

        // 3. 第三个参数传 true，声明该兴趣注册在客户端断线期间依然保留
        region.registerInterest("ALL_KEYS", InterestResultPolicy.NONE, true);

        // 4. 【关键新增】必须调用 readyForEvents()，服务端才会开始推送事件
        cache.readyForEvents();

        // 优雅停机时传入 keepAlive=true，通知服务端保留队列以便下次重连继续消费
        Runtime.getRuntime().addShutdownHook(new Thread(() -> {
            if (!cache.isClosed()) {
                cache.close(true);
            }
        }));

        System.out.println(">>> Durable 订阅客户端已启动并调用 readyForEvents()，开始接收事件...");

        // 定期打印消费进度
        while (true) {
            Thread.sleep(5000);
            System.out.println("[Consumer] 累计已消费事件数: " + RECEIVED_COUNT.get());
        }
    }

    private static void slowConsume() {
        try {
            // 模拟业务处理耗时 30ms（约 33 条/秒），远低于生产端 300 条/秒的写入速率
            Thread.sleep(30);
            RECEIVED_COUNT.incrementAndGet();
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
    }
}
