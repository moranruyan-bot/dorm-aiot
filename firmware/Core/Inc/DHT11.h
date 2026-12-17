#ifndef __DHT11_H
#define __DHT11_H

#include "main.h"

/* DHT11 数据引脚（PA1，开漏输出 + 模块板载上拉） */
#define DHT11_GPIO_PORT  GPIOA
#define DHT11_GPIO_PIN   GPIO_PIN_1

void DHT11_Init(void);
uint8_t DHT11_Read(uint8_t *humi, uint8_t *temp);

#endif
