#pragma once
struct pbuf;
int cp_capture(struct pbuf *);
#define LWIP_HOOK_IP4_INPUT(packet, input) cp_capture(packet)
