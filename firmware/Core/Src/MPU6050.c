#include "main.h"
#include "MyI2C.h"
#include "MPU6050_Reg.h"

#define MPU6050_ADDRESS		0xD0		//MPU6050的I2C从机地址

/**
  * 函    数：MPU6050写寄存器
  * 参    数：RegAddress 寄存器地址，范围：参考MPU6050手册的寄存器描述
  * 参    数：Data 要写入寄存器的数据，范围：0x00~0xFF
  * 返 回 值：无
  */
void MPU6050_WriteReg(uint8_t RegAddress, uint8_t Data)
{
	MyI2C_Start();						//I2C起始
	MyI2C_SendByte(MPU6050_ADDRESS);	//发送从机地址，读写位为0，表示即将写入
	MyI2C_ReceiveAck();					//接收应答
	MyI2C_SendByte(RegAddress);			//发送寄存器地址
	MyI2C_ReceiveAck();					//接收应答
	MyI2C_SendByte(Data);				//发送要写入寄存器的数据
	MyI2C_ReceiveAck();					//接收应答
	MyI2C_Stop();						//I2C终止
}

/**
  * 函    数：MPU6050读寄存器
  * 参    数：RegAddress 寄存器地址，范围：参考MPU6050手册的寄存器描述
  * 返 回 值：读取寄存器的数据，范围：0x00~0xFF
  */
uint8_t MPU6050_ReadReg(uint8_t RegAddress)
{
	uint8_t Data;
	
	MyI2C_Start();						//I2C起始
	MyI2C_SendByte(MPU6050_ADDRESS);	//发送从机地址，读写位为0，表示即将写入
	MyI2C_ReceiveAck();					//接收应答
	MyI2C_SendByte(RegAddress);			//发送寄存器地址
	MyI2C_ReceiveAck();					//接收应答
	
	MyI2C_Start();						//I2C重复起始
	MyI2C_SendByte(MPU6050_ADDRESS | 0x01);	//发送从机地址，读写位为1，表示即将读取
	MyI2C_ReceiveAck();					//接收应答
	Data = MyI2C_ReceiveByte();			//接收指定寄存器的数据
	MyI2C_SendAck(1);					//发送应答，给从机非应答，终止从机的数据输出
	MyI2C_Stop();						//I2C终止
	
	return Data;
}

/**
  * 函    数：MPU6050初始化
  * 参    数：无
  * 返 回 值：无
  */
void MPU6050_Init(void)
{
	MyI2C_Init();									//先初始化底层的I2C
	
	/*MPU6050寄存器初始化，需要对照MPU6050手册的寄存器描述配置，此处仅配置了部分重要的寄存器*/
	MPU6050_WriteReg(MPU6050_PWR_MGMT_1, 0x01);		//电源管理寄存器1，取消睡眠模式，选择时钟源为X轴陀螺仪
	MPU6050_WriteReg(MPU6050_PWR_MGMT_2, 0x00);		//电源管理寄存器2，保持默认值0，所有轴均不待机
	MPU6050_WriteReg(MPU6050_SMPLRT_DIV, 0x09);		//采样率分频寄存器，配置采样率
	MPU6050_WriteReg(MPU6050_CONFIG, 0x06);			//配置寄存器，配置DLPF
	MPU6050_WriteReg(MPU6050_GYRO_CONFIG, 0x18);	//陀螺仪配置寄存器，选择满量程为±2000°/s
	MPU6050_WriteReg(MPU6050_ACCEL_CONFIG, 0x00);	//加速度计配置寄存器，选择满量程为±2g（1g=16384，匹配端侧AI训练数据）
}

/**
  * 函    数：MPU6050 自动恢复（总线恢复 + 重新初始化）
  * 说    明：通讯异常/被拽松时调用，尝试自动自救
  */
void MPU6050_Recover(void)
{
	MyI2C_BusRecover();
	MPU6050_Init();
}

/**
  * 函    数：MPU6050获取ID号
  * 参    数：无
  * 返 回 值：MPU6050的ID号
  */
uint8_t MPU6050_GetID(void)
{
	return MPU6050_ReadReg(MPU6050_WHO_AM_I);		//返回WHO_AM_I寄存器的值
}

/**
  * 函    数：MPU6050突发读（一次读多个连续寄存器，比逐个读快 10 倍以上）
  * 参    数：RegAddr 起始寄存器地址，Buf 数据缓冲，Len 读取长度
  * 返 回 值：无
  * 说    明：前 Len-1 字节主机应答(ACK)，最后字节非应答(NACK) 后停止
  */
static void MPU6050_ReadRegs(uint8_t RegAddr, uint8_t *Buf, uint8_t Len)
{
	uint8_t i;
	MyI2C_Start();
	MyI2C_SendByte(MPU6050_ADDRESS);			//从机地址+写
	MyI2C_ReceiveAck();
	MyI2C_SendByte(RegAddr);					//起始寄存器地址
	MyI2C_ReceiveAck();
	MyI2C_Start();								//重复起始
	MyI2C_SendByte(MPU6050_ADDRESS | 0x01);		//从机地址+读
	MyI2C_ReceiveAck();
	for (i = 0; i < Len; i++)
	{
		Buf[i] = MyI2C_ReceiveByte();
		MyI2C_SendAck(i < Len - 1 ? 0 : 1);		//前 Len-1 应答，最后非应答
	}
	MyI2C_Stop();
}

/**
  * 函    数：MPU6050获取数据
  * 参    数：AccX AccY AccZ 加速度计X、Y、Z轴的数据，范围：-32768~32767
  * 参    数：GyroX GyroY GyroZ 陀螺仪X、Y、Z轴的数据，范围：-32768~32767
  * 返 回 值：无
  * 说    明：一次突发读 14 字节（加速度6+温度2+陀螺仪6），大幅提速
  */
void MPU6050_GetData(int16_t *AccX, int16_t *AccY, int16_t *AccZ, 
						int16_t *GyroX, int16_t *GyroY, int16_t *GyroZ)
{
	uint8_t buf[14];
	MPU6050_ReadRegs(MPU6050_ACCEL_XOUT_H, buf, 14);	//从 ACCEL_XOUT_H(0x3B) 连读 14 字节

	*AccX  = (int16_t)((buf[0]  << 8) | buf[1]);		//加速度 X
	*AccY  = (int16_t)((buf[2]  << 8) | buf[3]);		//加速度 Y
	*AccZ  = (int16_t)((buf[4]  << 8) | buf[5]);		//加速度 Z
	/* buf[6],buf[7] = 温度，跳过 */
	*GyroX = (int16_t)((buf[8]  << 8) | buf[9]);		//陀螺仪 X
	*GyroY = (int16_t)((buf[10] << 8) | buf[11]);		//陀螺仪 Y
	*GyroZ = (int16_t)((buf[12] << 8) | buf[13]);		//陀螺仪 Z
}
