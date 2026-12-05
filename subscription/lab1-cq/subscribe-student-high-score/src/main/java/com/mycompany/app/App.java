package com.mycompany.app;

import org.apache.geode.cache.client.ClientCache;
import org.apache.geode.cache.client.ClientCacheFactory;
import org.apache.geode.cache.query.*;
import org.apache.geode.pdx.PdxInstance;

import java.time.LocalTime;
import java.time.format.DateTimeFormatter;
import java.util.Scanner;

/**
 * Hello world!
 */
public class App {

    public static void main(String[] args) throws Exception {
        ClientCache cache = new ClientCacheFactory()
                .addPoolLocator("127.0.0.1", 10334)
                .set("name", "subscribe-student-high-score") // 指定可读名称
                .setPoolSubscriptionEnabled(true)
                .setPdxReadSerialized(true) // 关键配置：以 PdxInstance 形式直接读取，无需反序列化为 Java 类
                .set("log-level", "warn")
                .create();

        QueryService queryService = cache.getQueryService();

        CqAttributesFactory cqFactory = new CqAttributesFactory();
        cqFactory.addCqListener(new CqListener() {
            private final DateTimeFormatter fmt = DateTimeFormatter.ofPattern("HH:mm:ss");

            @Override
            public void onEvent(CqEvent event) {
                Object newValue = event.getNewValue();
                if (newValue instanceof PdxInstance) {
                    PdxInstance pdx = (PdxInstance) newValue;
                    String name = (String) pdx.getField("name");
                    Integer score = (Integer) pdx.getField("score");

                    System.out.printf("[%s] 收到高分通知! -> 姓名: %-6s | 成绩: %d (事件类型: %s)%n",
                            LocalTime.now().format(fmt),
                            name,
                            score,
                            event.getQueryOperation());
                }
            }

            @Override
            public void onError(CqEvent event) {
                System.err.println("CQ 发生错误: " + event.getThrowable().getMessage());
            }

            @Override
            public void close() {
                System.out.println("CQ 监听器已关闭。");
            }
        });

        String cqName = "HighScoreAlertCQ_Independent";
        String oql = "SELECT * FROM /Scores s WHERE s.score > 80";

        CqQuery highScoreCq = queryService.newCq(cqName, oql, cqFactory.create());
        SelectResults<Struct> initialResults = highScoreCq.executeWithInitialResults();

        System.out.println("=== [独立订阅端] 已启动，实时监听成绩 > 80 分的学生 (当前已有 " + initialResults.size() + " 条高分记录) ===");
        System.out.println("按回车键退出程序...\n");

        new Scanner(System.in).nextLine();

        highScoreCq.close();
        cache.close();
    }
}
