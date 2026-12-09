package com.example.gemfire_client;

import org.apache.geode.cache.client.ClientCache; 
import org.apache.geode.cache.client.ClientRegionShortcut;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.data.gemfire.client.ClientRegionFactoryBean;

@Configuration
public class GemfireConfig {

    @Bean("ExampleRegion")
    public ClientRegionFactoryBean<String, Object> myLargeRegion(ClientCache gemfireCache) {
        ClientRegionFactoryBean<String, Object> region = new ClientRegionFactoryBean<>();
        region.setCache(gemfireCache);
        region.setShortcut(ClientRegionShortcut.PROXY);
        region.setName("ExampleRegion"); // 必须和服务端 Region 名称一致
        return region;
    }
}
