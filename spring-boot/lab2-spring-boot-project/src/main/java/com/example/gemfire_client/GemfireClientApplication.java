package com.example.gemfire_client;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.CommandLineRunner;
import org.springframework.context.annotation.Bean;

import java.util.Map;


@SpringBootApplication
public class GemfireClientApplication {

	public static void main(String[] args) {
		SpringApplication.run(GemfireClientApplication.class, args);
	}
    @Bean
    CommandLineRunner run(GemfireProducerService producer) {
        return args -> {
            // 发送单条 JSON 消息
            String msg = "{\"orderId\":\"1001\", \"status\":\"ACTIVE\", \"amount\":99.5}";
            producer.sendJsonMessage("order-1001", msg);

            // 批量发送
            producer.sendBatch(Map.of(
                "order-1002", "{\"orderId\":\"1002\", \"status\":\"ACTIVE\", \"amount\":120.0}",
                "order-1003", "{\"orderId\":\"1003\", \"status\":\"CANCELLED\", \"amount\":50.0}"
            ));

            System.out.println("消息发送完成！");
        };
    }
}
