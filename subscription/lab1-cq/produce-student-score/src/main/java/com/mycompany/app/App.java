package com.mycompany.app;


import org.apache.geode.cache.Region;
import org.apache.geode.cache.client.ClientCache;
import org.apache.geode.cache.client.ClientCacheFactory;
import org.apache.geode.cache.client.ClientRegionShortcut;
import org.apache.geode.pdx.PdxInstance;

import java.time.LocalTime;
import java.time.format.DateTimeFormatter;
import java.util.Random;

/**
 * Hello world!
 */
public class App {

    private static final String[] NAMES = {"张三", "李四", "王五", "赵六", "孙七", "周八", "吴九", "郑十"};

    public static void main(String[] args) throws InterruptedException {
        ClientCache cache = new ClientCacheFactory()
                .addPoolLocator("127.0.0.1", 10334)
                .set("name", "produce-student-score") // 指定可读名称
                .set("log-level", "warn")
                .create();

        Region<String, PdxInstance> scoresRegion = cache
                .<String, PdxInstance>createClientRegionFactory(ClientRegionShortcut.PROXY)
                .create("Scores");

        Random random = new Random();
        DateTimeFormatter fmt = DateTimeFormatter.ofPattern("HH:mm:ss");

        System.out.println("=== [独立写入端] 开始每秒写入学生成绩 (Ctrl+C 停止) ===\n");

        int count = 1;
        while (true) {
            String id = "STU-" + (count++);
            String name = NAMES[random.nextInt(NAMES.length)] + "_" + random.nextInt(100);
            int score = 50 + random.nextInt(51);

            // 直接通过 PdxInstanceFactory 构建结构化数据，无需实体类
            PdxInstance record = cache.createPdxInstanceFactory("StudentScore")
                    .writeString("id", id)
                    .writeString("name", name)
                    .writeInt("score", score)
                    .markIdentityField("id")
                    .create();

            scoresRegion.put(id, record);

            String mark = score > 80 ? " [>80, 应触发推送]" : "";
            System.out.printf("[%s] 已写入 -> 姓名: %-8s | 成绩: %d%s%n",
                    LocalTime.now().format(fmt), name, score, mark);

            Thread.sleep(1000);
        }
    }
    
}
