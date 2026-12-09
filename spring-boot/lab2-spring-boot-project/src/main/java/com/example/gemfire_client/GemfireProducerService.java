package com.example.gemfire_client;

import jakarta.annotation.Resource;
import org.apache.geode.cache.Region;
import org.apache.geode.pdx.JSONFormatter;
import org.apache.geode.pdx.PdxInstance;
import org.springframework.stereotype.Service;

import java.util.HashMap;
import java.util.Map;

@Service
public class GemfireProducerService {

    @Resource(name = "ExampleRegion")
    private Region<String, Object> region;

    /**
     * 1. 单条发送（直接存对象或字符串）
     */
    public void sendMessage(String key, Object value) {
        region.put(key, value);
    }

    /**
     * 2. 发送 JSON 消息并转为 PDX（强烈推荐）
     * 好处：服务端和消费者都不需要引入相同的 Java 实体类，且下游 CQ 可以直接用 WHERE status = 'ACTIVE' 过滤
     */
    public void sendJsonMessage(String key, String jsonPayload) {
        PdxInstance pdxInstance = JSONFormatter.fromJSON(jsonPayload);
        region.put(key, pdxInstance);
    }

    /**
     * 3. 批量发送（高吞吐场景首选，大幅减少网络往返）
     */
    public void sendBatch(Map<String, String> jsonMessages) {
        Map<String, Object> batchMap = new HashMap<>(jsonMessages.size());
        jsonMessages.forEach((k, json) -> batchMap.put(k, JSONFormatter.fromJSON(json)));

        // 建议单次 putAll 控制在 500 ~ 2000 条之间，避免单包过大超时
        region.putAll(batchMap);
    }
}
