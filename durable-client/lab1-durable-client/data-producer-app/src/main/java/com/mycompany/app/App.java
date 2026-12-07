package com.mycompany.app;

import org.apache.geode.cache.Region;
import org.apache.geode.cache.client.ClientCache;
import org.apache.geode.cache.client.ClientCacheFactory;
import org.apache.geode.cache.client.ClientRegionShortcut;
import java.util.concurrent.atomic.AtomicLong;
import java.util.Random;


/**
 * Hello world!
 */
public class App {

private static final AtomicLong RECEIVED_COUNT = new AtomicLong(0);


public static void main(String[] args) throws InterruptedException {
        ClientCache cache = new ClientCacheFactory()
                .addPoolLocator("127.0.0.1", 10334)
                .setPoolSubscriptionEnabled(false) // 纯写入端不需要订阅
                .set("name", "data-producer-lab")
                .create();

        Region<String, byte[]> region = cache.<String, byte[]>createClientRegionFactory(ClientRegionShortcut.PROXY)
                .create("ApplicationCache");

        // 构造 20KB 的模拟业务负载
        byte[] payload = new byte[20 * 1024];
        new Random().nextBytes(payload);

        System.out.println(">>> 写入压测端已启动，目标速率: ~300 puts/sec...");
        long count = 0;
        while (true) {
            // 固定在 500 个 Key 内循环更新，保证 Region 条目数恒定 <= 500，但事件源源不断产生
            String key = "session-key-" + (count % 500);
            region.put(key, payload);
            count++;

            if (count % 300 == 0) {
                System.out.println("[Producer] 已写入更新次数: " + count);
                // 控制速率在 ~300 次/秒
                Thread.sleep(1000);
            }
        }
    }


}
