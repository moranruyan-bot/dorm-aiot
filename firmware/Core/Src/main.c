/* USER CODE BEGIN Header */
/**
  ******************************************************************************
  * @file           : main.c
  * @brief          : Main program body
  ******************************************************************************
  * @attention
  *
  * Copyright (c) 2026 STMicroelectronics.
  * All rights reserved.
  *
  * This software is licensed under terms that can be found in the LICENSE file
  * in the root directory of this software component.
  * If no LICENSE file comes with this software, it is provided AS-IS.
  *
  ******************************************************************************
  */
/* USER CODE END Header */
/* Includes ------------------------------------------------------------------*/
#include "main.h"

/* Private includes ----------------------------------------------------------*/
/* USER CODE BEGIN Includes */
#include "OLED.h"
#include "MPU6050.h"
#include "DHT11.h"
#include "Delay.h"
#include "Serial.h"
#include "model.h"
#include "model_gesture.h"
/* USER CODE END Includes */

/* Private typedef -----------------------------------------------------------*/
/* USER CODE BEGIN PTD */

/* USER CODE END PTD */

/* Private define ------------------------------------------------------------*/
/* USER CODE BEGIN PD */

/* USER CODE END PD */

/* Private macro -------------------------------------------------------------*/
/* USER CODE BEGIN PM */

/* USER CODE END PM */

/* Private variables ---------------------------------------------------------*/
UART_HandleTypeDef huart1;

/* USER CODE BEGIN PV */

/* USER CODE END PV */

/* Private function prototypes -----------------------------------------------*/
void SystemClock_Config(void);
static void MX_GPIO_Init(void);
static void MX_USART1_UART_Init(void);
/* USER CODE BEGIN PFP */

/* USER CODE END PFP */

/* Private user code ---------------------------------------------------------*/
/* USER CODE BEGIN 0 */

/* INT8 推理：输入加速度 ax/ay/az，返回姿态 0平放/1侧放/2倒放 */
int8_t ai_infer(int16_t ax, int16_t ay, int16_t az)
{
  int8_t x[INPUT_DIM] = { ax >> 8, ay >> 8, az >> 8 };
  int32_t z1[HIDDEN_DIM];
  int8_t a1[HIDDEN_DIM];
  int32_t z2[OUTPUT_DIM];
  int8_t i, j, k;
  int32_t t;

  /* 层1：z1 = W1 * x + b1 */
  for (j = 0; j < HIDDEN_DIM; j++)
  {
    z1[j] = b1[j];
    for (i = 0; i < INPUT_DIM; i++)
    {
      z1[j] += (int32_t)W1[i * HIDDEN_DIM + j] * x[i];
    }
  }
  /* ReLU + 层间量化到 int8 */
  for (j = 0; j < HIDDEN_DIM; j++)
  {
    t = z1[j] > 0 ? z1[j] : 0;
    t = (t * LAYER1_MUL) >> LAYER1_SHIFT;
    if (t > 127) t = 127;
    if (t < -127) t = -127;
    a1[j] = (int8_t)t;
  }
  /* 层2：z2 = W2 * a1 + b2 */
  for (k = 0; k < OUTPUT_DIM; k++)
  {
    z2[k] = b2[k];
    for (j = 0; j < HIDDEN_DIM; j++)
    {
      z2[k] += (int32_t)W2[j * OUTPUT_DIM + k] * a1[j];
    }
  }
  /* argmax */
  k = 0;
  if (z2[1] > z2[k]) k = 1;
  if (z2[2] > z2[k]) k = 2;
  return k;
}

/* ===== 端侧时序手势识别 ===== */
static int16_t  g_win[G_T][G_C];    // 50帧 x 6轴 缓冲
static uint8_t  g_cnt = 0;           // 已填帧数
static uint8_t  g_last = 255;        // 最近一次端侧手势结果（255=未知）
static uint8_t  g_cloud = 255;       // 云端复核确认的手势（255=未知）
static uint8_t  g_cloud_shown = 254; // 已显示的云端结果（254=强制首次刷新）
static uint8_t  g_temp = 0;          // 最近温湿度（供上报/报警）
static uint8_t  g_humi = 0;
static uint16_t g_mpu_dead = 0;      // MPU6050 连续全0计数（触发自愈）
static uint8_t  g_fall = 0;          // 跌倒脉冲（1=本帧检测到冲击）
static uint16_t g_fall_cool = 0;     // 跌倒检测冷却计数
static char     g_rxbuf[16];
static uint8_t  g_rxlen = 0;

/* 串口轮询：解析云端下发的 "C:<n>\n" */
static void uart_poll(void)
{
  if (USART1->SR & USART_SR_RXNE)
  {
    char ch = (char)(USART1->DR & 0xFF);
    if (ch == '\n')
    {
      g_rxbuf[g_rxlen] = '\0';
      if (g_rxlen >= 3 && g_rxbuf[0] == 'C' && g_rxbuf[1] == ':')
      {
        g_cloud = (uint8_t)(g_rxbuf[2] - '0');
      }
      g_rxlen = 0;
    }
    else if (g_rxlen < sizeof(g_rxbuf) - 1)
    {
      g_rxbuf[g_rxlen++] = ch;
    }
  }
}

/* 时间窗特征提取：每轴 6 个特征（均值/方差/最小/最大/峰峰值/平均绝对差分）*/
static void gesture_extract(float *feat)
{
  uint8_t c, t, k = 0;
  for (c = 0; c < G_C; c++)
  {
    float sum = 0, mean, var = 0, mad = 0;
    int16_t mn = 32767, mx = -32768;
    for (t = 0; t < G_T; t++) sum += g_win[t][c];
    mean = sum / G_T;
    for (t = 0; t < G_T; t++)
    {
      float d = g_win[t][c] - mean;
      var += d * d;
      if (g_win[t][c] < mn) mn = g_win[t][c];
      if (g_win[t][c] > mx) mx = g_win[t][c];
    }
    var /= G_T;
    for (t = 1; t < G_T; t++)
    {
      int32_t d = (int32_t)g_win[t][c] - g_win[t-1][c];
      if (d < 0) d = -d;
      mad += d;
    }
    mad /= (G_T - 1);
    /* 朝向无关的动态特征，顺序：方差 / 峰峰值 / 平均差分 / 过零率 */
    feat[k++] = var;
    feat[k++] = (float)(mx - mn);
    feat[k++] = mad;
    {
      uint8_t zc = 0;
      for (t = 1; t < G_T; t++)
      {
        float a = g_win[t][c] - mean;
        float b = g_win[t-1][c] - mean;
        int sa = (a > 0) ? 1 : ((a < 0) ? -1 : 0);
        int sb = (b > 0) ? 1 : ((b < 0) ? -1 : 0);
        if (sa != sb) zc++;
      }
      feat[k++] = (float)zc / (G_T - 1);
    }
  }
  /* 归一化（用训练导出的 mu/sd）*/
  for (t = 0; t < G_NF; t++)
  {
    feat[t] = (feat[t] - G_FEAT_MU[t]) / G_FEAT_SD[t];
  }
}

/* INT8 量化推理，返回手势类别 */
static uint8_t gesture_infer(const float *feat)
{
  int8_t  xq[G_NF];
  int32_t z1[G_HID];
  int8_t  a1[G_HID];
  int32_t z2[G_NCLS];
  uint8_t i, j;
  int32_t t;

  /* 输入量化到 int8 */
  for (i = 0; i < G_NF; i++)
  {
    float v = feat[i] * G_IN_SCALE;
    if (v > 127.0f) v = 127.0f;
    if (v < -127.0f) v = -127.0f;
    xq[i] = (int8_t)(v >= 0 ? (int32_t)(v + 0.5f) : (int32_t)(v - 0.5f));
  }
  /* 层1 */
  for (j = 0; j < G_HID; j++)
  {
    z1[j] = G_B1[j];
    for (i = 0; i < G_NF; i++) z1[j] += (int32_t)G_W1[i * G_HID + j] * xq[i];
  }
  for (j = 0; j < G_HID; j++)
  {
    t = z1[j] > 0 ? z1[j] : 0;
    t = (t * G_M1) >> G_M1_SHIFT;
    if (t > 127) t = 127;
    if (t < -127) t = -127;
    a1[j] = (int8_t)t;
  }
  /* 层2 */
  for (j = 0; j < G_NCLS; j++)
  {
    z2[j] = G_B2[j];
    for (i = 0; i < G_HID; i++) z2[j] += (int32_t)G_W2[i * G_NCLS + j] * a1[i];
  }
  /* argmax */
  j = 0;
  for (i = 1; i < G_NCLS; i++) if (z2[i] > z2[j]) j = i;
  return j;
}

/* USER CODE END 0 */

/**
  * @brief  The application entry point.
  * @retval int
  */
int main(void)
{

  /* USER CODE BEGIN 1 */

  /* USER CODE END 1 */

  /* MCU Configuration--------------------------------------------------------*/

  /* Reset of all peripherals, Initializes the Flash interface and the Systick. */
  HAL_Init();

  /* USER CODE BEGIN Init */

  /* USER CODE END Init */

  /* Configure the system clock */
  SystemClock_Config();

  /* USER CODE BEGIN SysInit */

  /* USER CODE END SysInit */

  /* Initialize all configured peripherals */
  MX_GPIO_Init();
  MX_USART1_UART_Init();
  /* USER CODE BEGIN 2 */
  OLED_Init();
  OLED_ShowString(1, 1, "Hello dorm!");
  MPU6050_Init();
  OLED_ShowString(2, 1, "ID:");
  OLED_ShowHexNum(2, 4, MPU6050_GetID(), 2);
  DHT11_Init();
  /* USER CODE END 2 */

  /* Infinite loop */
  /* USER CODE BEGIN WHILE */
  while (1)
  {
    /* USER CODE END WHILE */

    /* USER CODE BEGIN 3 */
    int16_t ax, ay, az, gx, gy, gz;
    MPU6050_GetData(&ax, &ay, &az, &gx, &gy, &gz);

    /* MPU6050 自愈：连续 100 帧(约2秒)全0 -> 总线恢复+重新初始化 */
    if (ax == 0 && ay == 0 && az == 0 && gx == 0 && gy == 0 && gz == 0)
    {
      if (++g_mpu_dead >= 100)
      {
        g_mpu_dead = 0;
        MPU6050_Recover();
      }
    }
    else
    {
      g_mpu_dead = 0;
    }

    /* 跌倒检测：加速度幅值超阈值(冲击) → 报警脉冲，带冷却 */
    {
      int64_t mag2 = (int64_t)ax * ax + (int64_t)ay * ay + (int64_t)az * az;
      if (mag2 > (int64_t)28000 * 28000 && g_fall_cool == 0)   /* 约 1.7g 冲击 */
      {
        g_fall = 1;
        g_fall_cool = 50;      /* 冷却约 1 秒，避免连报 */
      }
      else
      {
        g_fall = 0;
      }
      if (g_fall_cool) g_fall_cool--;
    }

    /* 收云端复核结果并显示到第四行 */
    uart_poll();
    if (g_cloud != g_cloud_shown)
    {
      g_cloud_shown = g_cloud;
      OLED_ShowString(4, 1, "Cloud:");
      OLED_ShowString(4, 7, "          ");   /* 10 空格，覆盖第7~16列（勿越界）*/
      if (g_cloud < G_NCLS) OLED_ShowString(4, 7, (char *)G_NAMES[g_cloud]);
    }

    /* 填入手势窗口缓冲 */
    g_win[g_cnt][0] = ax; g_win[g_cnt][1] = ay; g_win[g_cnt][2] = az;
    g_win[g_cnt][3] = gx; g_win[g_cnt][4] = gy; g_win[g_cnt][5] = gz;
    g_cnt++;

    /* 窗口满 → 端侧时序推理 + 读温湿度 */
    if (g_cnt >= G_T)
    {
      float feat[G_NF];
      uint8_t t, h;
      if (DHT11_Read(&h, &t) == 0) { g_humi = h; g_temp = t; }  /* 1Hz 读温湿度 */
      gesture_extract(feat);
      g_last = gesture_infer(feat);
      OLED_ShowString(3, 1, "Edge:");
      OLED_ShowString(3, 6, "           ");
      OLED_ShowString(3, 6, (char *)G_NAMES[g_last]);
      g_cnt = 0;
    }

    /* 串口上报：温湿度 + 6轴 + 端侧手势（9 字段）*/
    Serial_SendNumber(g_temp, 2); Serial_SendByte(',');
    Serial_SendNumber(g_humi, 2); Serial_SendByte(',');
    Serial_SendNumber((uint32_t)(ax + 32768), 5); Serial_SendByte(',');
    Serial_SendNumber((uint32_t)(ay + 32768), 5); Serial_SendByte(',');
    Serial_SendNumber((uint32_t)(az + 32768), 5); Serial_SendByte(',');
    Serial_SendNumber((uint32_t)(gx + 32768), 5); Serial_SendByte(',');
    Serial_SendNumber((uint32_t)(gy + 32768), 5); Serial_SendByte(',');
    Serial_SendNumber((uint32_t)(gz + 32768), 5); Serial_SendByte(',');
    Serial_SendNumber(g_last, 3);
    Serial_SendByte(',');
    Serial_SendNumber(g_fall, 1);
    Serial_SendString("\r\n");

    Delay_ms(12);
  }
  /* USER CODE END 3 */
}

/**
  * @brief System Clock Configuration
  * @retval None
  */
void SystemClock_Config(void)
{
  RCC_OscInitTypeDef RCC_OscInitStruct = {0};
  RCC_ClkInitTypeDef RCC_ClkInitStruct = {0};

  /** Initializes the RCC Oscillators according to the specified parameters
  * in the RCC_OscInitTypeDef structure.
  */
  RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_HSE;
  RCC_OscInitStruct.HSEState = RCC_HSE_ON;
  RCC_OscInitStruct.HSEPredivValue = RCC_HSE_PREDIV_DIV1;
  RCC_OscInitStruct.HSIState = RCC_HSI_ON;
  RCC_OscInitStruct.PLL.PLLState = RCC_PLL_ON;
  RCC_OscInitStruct.PLL.PLLSource = RCC_PLLSOURCE_HSE;
  RCC_OscInitStruct.PLL.PLLMUL = RCC_PLL_MUL9;
  if (HAL_RCC_OscConfig(&RCC_OscInitStruct) != HAL_OK)
  {
    Error_Handler();
  }

  /** Initializes the CPU, AHB and APB buses clocks
  */
  RCC_ClkInitStruct.ClockType = RCC_CLOCKTYPE_HCLK|RCC_CLOCKTYPE_SYSCLK
                              |RCC_CLOCKTYPE_PCLK1|RCC_CLOCKTYPE_PCLK2;
  RCC_ClkInitStruct.SYSCLKSource = RCC_SYSCLKSOURCE_PLLCLK;
  RCC_ClkInitStruct.AHBCLKDivider = RCC_SYSCLK_DIV1;
  RCC_ClkInitStruct.APB1CLKDivider = RCC_HCLK_DIV2;
  RCC_ClkInitStruct.APB2CLKDivider = RCC_HCLK_DIV1;

  if (HAL_RCC_ClockConfig(&RCC_ClkInitStruct, FLASH_LATENCY_2) != HAL_OK)
  {
    Error_Handler();
  }
}

/**
  * @brief USART1 Initialization Function
  * @param None
  * @retval None
  */
static void MX_USART1_UART_Init(void)
{

  /* USER CODE BEGIN USART1_Init 0 */

  /* USER CODE END USART1_Init 0 */

  /* USER CODE BEGIN USART1_Init 1 */

  /* USER CODE END USART1_Init 1 */
  huart1.Instance = USART1;
  huart1.Init.BaudRate = 115200;
  huart1.Init.WordLength = UART_WORDLENGTH_8B;
  huart1.Init.StopBits = UART_STOPBITS_1;
  huart1.Init.Parity = UART_PARITY_NONE;
  huart1.Init.Mode = UART_MODE_TX_RX;
  huart1.Init.HwFlowCtl = UART_HWCONTROL_NONE;
  huart1.Init.OverSampling = UART_OVERSAMPLING_16;
  if (HAL_UART_Init(&huart1) != HAL_OK)
  {
    Error_Handler();
  }
  /* USER CODE BEGIN USART1_Init 2 */

  /* USER CODE END USART1_Init 2 */

}

/**
  * @brief GPIO Initialization Function
  * @param None
  * @retval None
  */
static void MX_GPIO_Init(void)
{
  GPIO_InitTypeDef GPIO_InitStruct = {0};
  /* USER CODE BEGIN MX_GPIO_Init_1 */

  /* USER CODE END MX_GPIO_Init_1 */

  /* GPIO Ports Clock Enable */
  __HAL_RCC_GPIOC_CLK_ENABLE();
  __HAL_RCC_GPIOD_CLK_ENABLE();
  __HAL_RCC_GPIOA_CLK_ENABLE();
  __HAL_RCC_GPIOB_CLK_ENABLE();

  /*Configure GPIO pin Output Level */
  HAL_GPIO_WritePin(LED_GPIO_Port, LED_Pin, GPIO_PIN_RESET);

  /*Configure GPIO pin Output Level */
  HAL_GPIO_WritePin(GPIOA, GPIO_PIN_1, GPIO_PIN_RESET);

  /*Configure GPIO pin Output Level */
  HAL_GPIO_WritePin(GPIOB, GPIO_PIN_10|GPIO_PIN_11|GPIO_PIN_8|GPIO_PIN_9, GPIO_PIN_RESET);

  /*Configure GPIO pin : LED_Pin */
  GPIO_InitStruct.Pin = LED_Pin;
  GPIO_InitStruct.Mode = GPIO_MODE_OUTPUT_PP;
  GPIO_InitStruct.Pull = GPIO_NOPULL;
  GPIO_InitStruct.Speed = GPIO_SPEED_FREQ_LOW;
  HAL_GPIO_Init(LED_GPIO_Port, &GPIO_InitStruct);

  /*Configure GPIO pin : PA1 */
  GPIO_InitStruct.Pin = GPIO_PIN_1;
  GPIO_InitStruct.Mode = GPIO_MODE_OUTPUT_OD;
  GPIO_InitStruct.Pull = GPIO_NOPULL;
  GPIO_InitStruct.Speed = GPIO_SPEED_FREQ_HIGH;
  HAL_GPIO_Init(GPIOA, &GPIO_InitStruct);

  /*Configure GPIO pins : PB10 PB11 PB8 PB9 */
  GPIO_InitStruct.Pin = GPIO_PIN_10|GPIO_PIN_11|GPIO_PIN_8|GPIO_PIN_9;
  GPIO_InitStruct.Mode = GPIO_MODE_OUTPUT_OD;
  GPIO_InitStruct.Pull = GPIO_NOPULL;
  GPIO_InitStruct.Speed = GPIO_SPEED_FREQ_HIGH;
  HAL_GPIO_Init(GPIOB, &GPIO_InitStruct);

  /* USER CODE BEGIN MX_GPIO_Init_2 */

  /* USER CODE END MX_GPIO_Init_2 */
}

/* USER CODE BEGIN 4 */

/* USER CODE END 4 */

/**
  * @brief  This function is executed in case of error occurrence.
  * @retval None
  */
void Error_Handler(void)
{
  /* USER CODE BEGIN Error_Handler_Debug */
  /* User can add his own implementation to report the HAL error return state */
  __disable_irq();
  while (1)
  {
  }
  /* USER CODE END Error_Handler_Debug */
}
#ifdef USE_FULL_ASSERT
/**
  * @brief  Reports the name of the source file and the source line number
  *         where the assert_param error has occurred.
  * @param  file: pointer to the source file name
  * @param  line: assert_param error line source number
  * @retval None
  */
void assert_failed(uint8_t *file, uint32_t line)
{
  /* USER CODE BEGIN 6 */
  /* User can add his own implementation to report the file name and line number,
     ex: printf("Wrong parameters value: file %s on line %d\r\n", file, line) */
  /* USER CODE END 6 */
}
#endif /* USE_FULL_ASSERT */
