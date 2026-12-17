#include "Serial.h"

/**
  * @brief  串口初始化（USART1 已由 CubeMX 配置，此处仅确保使能）
  */
void Serial_Init(void)
{
    /* USART1 时钟、引脚、波特率已由 MX_USART1_UART_Init 配置，无需重复 */
}

/**
  * @brief  串口发送一个字节（寄存器方式，不依赖 HAL 时基，避免与软件延时冲突）
  */
void Serial_SendByte(uint8_t Byte)
{
    while (!(USART1->SR & USART_SR_TXE));   // 等待发送数据寄存器空
    USART1->DR = Byte;
}

/**
  * @brief  串口发送字符串
  */
void Serial_SendString(char *String)
{
    while (*String)
    {
        Serial_SendByte(*String++);
    }
}

/**
  * @brief  串口发送数字（十进制，指定长度，高位补空格）
  */
void Serial_SendNumber(uint32_t Number, uint8_t Length)
{
    uint8_t i;
    uint32_t pow10 = 1;
    for (i = 0; i < Length - 1; i++) pow10 *= 10;

    for (i = 0; i < Length; i++)
    {
        Serial_SendByte(Number / pow10 % 10 + '0');
        pow10 /= 10;
    }
}
