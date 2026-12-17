#include "DHT11.h"
#include "Delay.h"

/* 数据线电平宏：开漏模式下，写/读共用同一引脚 */
#define DHT11_OUT(x)  HAL_GPIO_WritePin(DHT11_GPIO_PORT, DHT11_GPIO_PIN, (GPIO_PinState)(x))
#define DHT11_IN()    HAL_GPIO_ReadPin(DHT11_GPIO_PORT, DHT11_GPIO_PIN)

/**
  * @brief  DHT11 初始化
  */
void DHT11_Init(void)
{
    DHT11_OUT(1);
    Delay_ms(1000);   // 上电后等 1s，让 DHT11 稳定
}

/**
  * @brief  读取一个字节
  */
static uint8_t DHT11_ReadByte(void)
{
    uint8_t i, data = 0;
    for (i = 0; i < 8; i++)
    {
        while (!DHT11_IN());            // 等待 50us 低电平（位起始）结束
        Delay_us(40);                   // 延时 40us，跳过 0/1 的判断窗口前段
        if (DHT11_IN())                 // 40us 后仍为高 => 该位是 1
        {
            data |= (0x80 >> i);
            while (DHT11_IN());         // 等待高电平结束
        }
    }
    return data;
}

/**
  * @brief  读取温湿度
  * @param  humi 湿度整数部分（0~100）
  * @param  temp 温度整数部分（0~50）
  * @retval 0 成功，1 失败（校验错或超时）
  */
uint8_t DHT11_Read(uint8_t *humi, uint8_t *temp)
{
    uint8_t buf[5];
    uint8_t i;

    /* 主机起始信号：拉低 18ms 以上 */
    DHT11_OUT(0);
    Delay_ms(18);
    DHT11_OUT(1);
    Delay_us(30);                       // 拉高 30us 后释放

    /* 等待 DHT11 响应：先拉低 80us 再拉高 80us */
    // 等待响应低电平出现（DHT11 拉低）
    uint16_t timeout = 0;
    while (DHT11_IN()) { if (++timeout > 1000) return 1; }   // 等低电平，超时返回失败
    // 等待响应低电平结束
    while (!DHT11_IN()) { if (++timeout > 1000) return 1; }
    // 等待响应高电平（80us）结束
    while (DHT11_IN()) { if (++timeout > 1000) return 1; }

    /* 读 40bit 数据 */
    for (i = 0; i < 5; i++)
    {
        buf[i] = DHT11_ReadByte();
    }

    /* 校验：前 4 字节之和 = 第 5 字节 */
    if (buf[0] + buf[1] + buf[2] + buf[3] != buf[4])
    {
        return 1;   // 校验失败
    }

    *humi = buf[0];
    *temp = buf[2];
    return 0;
}
