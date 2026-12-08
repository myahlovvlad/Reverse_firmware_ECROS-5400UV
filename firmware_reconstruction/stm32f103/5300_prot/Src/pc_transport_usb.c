#include "pc_transport.h"
#include "main.h"
#include "usb_device.h"
#include "usbd_cdc_if.h"
#include <string.h>

enum { RX_SIZE = 256, TX_SIZE = 2048, USB_PACKET_SIZE = 64 };

extern USBD_HandleTypeDef hUsbDeviceFS;
static uint8_t rx[RX_SIZE], tx[TX_SIZE], packet[USB_PACKET_SIZE];
static volatile uint16_t rx_head, rx_tail, tx_count;
static volatile bool rx_overrun, link_lost;

static uint32_t lock_interrupts(void)
{
    uint32_t state = __get_PRIMASK();
    __disable_irq();
    return state;
}

void pc_transport_init(void)
{
    MX_USB_DEVICE_Init();
}

void pc_transport_receive(const uint8_t *data, size_t length)
{
    if (rx_overrun) return;
    for (size_t i = 0; i < length; ++i) {
        uint16_t next = (rx_head + 1u) % RX_SIZE;
        if (next == rx_tail) {
            rx_overrun = true;
            return;
        }
        rx[rx_head] = data[i];
        rx_head = next;
    }
}

void pc_transport_link_lost(void)
{
    link_lost = true;
    rx_tail = rx_head;
    rx_overrun = false;
    tx_count = 0;
}

bool pc_transport_take_link_loss(void)
{
    uint32_t mask = lock_interrupts();
    bool lost = link_lost;
    link_lost = false;
    __set_PRIMASK(mask);
    return lost;
}

bool pc_transport_take_overrun(void)
{
    uint32_t mask = lock_interrupts();
    bool lost = rx_overrun;
    if (lost) rx_tail = rx_head;
    rx_overrun = false;
    __set_PRIMASK(mask);
    return lost;
}

bool pc_transport_read(uint8_t *byte)
{
    uint32_t mask = lock_interrupts();
    bool available = !link_lost && !rx_overrun && rx_tail != rx_head;
    if (available) {
        *byte = rx[rx_tail];
        rx_tail = (rx_tail + 1u) % RX_SIZE;
    }
    __set_PRIMASK(mask);
    return available;
}

void pc_transport_write(const char *bytes, size_t count)
{
    uint32_t mask = lock_interrupts();
    if (!link_lost && hUsbDeviceFS.dev_state == USBD_STATE_CONFIGURED) {
        if (count <= TX_SIZE - (size_t)tx_count) {
            memcpy(tx + tx_count, bytes, count);
            tx_count += (uint16_t)count;
        } else {
            // Do not continue emitting a truncated reply after an overloaded host.
            pc_transport_link_lost();
        }
    }
    __set_PRIMASK(mask);
}

void pc_transport_flush(void)
{
    uint32_t mask = lock_interrupts();
    if (tx_count && !link_lost && hUsbDeviceFS.dev_state == USBD_STATE_CONFIGURED) {
        USBD_CDC_HandleTypeDef *cdc = hUsbDeviceFS.pClassData;
        if (cdc && !cdc->TxState) {
            uint16_t length = tx_count < sizeof packet ? tx_count : sizeof packet;
            memcpy(packet, tx, length);
            if (CDC_Transmit_FS(packet, length) == USBD_OK) {
                tx_count -= length;
                memmove(tx, tx + length, tx_count);
            }
        }
    }
    __set_PRIMASK(mask);
}
