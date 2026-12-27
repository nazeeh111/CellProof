// Two endpoints on lwIP's internal loop interface. No host sockets or NICs.
// Only the transport lives here. The Modbus application uses wire.py.
#include <stdint.h>
#include <string.h>
#include "lwip/init.h"
#include "lwip/tcp.h"
#include "lwip/netif.h"
#include "lwip/timeouts.h"

static struct tcp_pcb *client, *server, *listener;
static unsigned char input[260];
static int initialized, connected, received, failed;
static uint32_t ticks;
typedef void (*observer)(const void *, int, unsigned);
static observer tap;
u32_t sys_now(void) { return ticks; }

int cp_capture(struct pbuf *p) {
    unsigned char buf[1536];
    if (tap && p->tot_len<=sizeof buf) {
        pbuf_copy_partial(p,buf,p->tot_len,0);
        tap(buf,p->tot_len,ticks);
    }
    return 0;
}

static void step(void) {
    ++ticks;
    netif_poll_all();
    sys_check_timeouts();
}

static err_t read_bytes(void *arg,struct tcp_pcb *pcb,struct pbuf *p,err_t error) {
    (void)arg;
    if (!p) {
        if (pcb==server) server=NULL;
        else client=NULL;
        return tcp_close(pcb);
    }
    if (error!=ERR_OK || received+p->tot_len>sizeof input) failed=1;
    else received+=pbuf_copy_partial(p,input+received,p->tot_len,0);
    tcp_recved(pcb,p->tot_len);
    pbuf_free(p);
    return ERR_OK;
}
static err_t on_client(void *arg,struct tcp_pcb *pcb,err_t e) {
    (void)arg;
    if (!e) {
        tcp_nagle_disable(pcb);
        tcp_recv(pcb,read_bytes);
        connected=1;
    }
    return e;
}
static err_t on_server(void *arg,struct tcp_pcb *pcb,err_t e) {
    (void)arg;
    if (!e) {
        server=pcb;
        tcp_nagle_disable(pcb);
        tcp_recv(pcb,read_bytes);
    }
    return e;
}

int cp_open(observer fn) {
    if (!initialized) { lwip_init(); initialized=1; }
    if (client || server || listener) return -1;
    connected=failed=received=0;
    tap=fn;
    ip_addr_t addr;
    IP_ADDR4(&addr,127,0,0,1);
    listener=tcp_new();
    if (!listener || tcp_bind(listener,&addr,502)!=ERR_OK) return -2;
    listener=tcp_listen(listener);
    if (!listener) return -3;
    tcp_accept(listener,on_server);
    client=tcp_new();
    if (!client || tcp_connect(client,&addr,502,on_client)!=ERR_OK) return -4;
    for (int i=0;i<1024 && (!connected || !server);i++) step();
    return connected && server ? 0 : -5;
}

int cp_send(int to_server,const void *data,int n,void *delivered) {
    if (!client || !server || n<1 || n>260) return -1;
    struct tcp_pcb *sender=to_server ? client : server;
    received=0;
    if (tcp_write(sender,data,(u16_t)n,TCP_WRITE_FLAG_COPY)!=ERR_OK) return -2;
    if (tcp_output(sender)!=ERR_OK) return -3;
    for (int i=0;i<1024 && received<n && !failed;i++) step();
    if (received!=n || failed) return -4;
    memcpy(delivered,input,n);
    return received;
}

void cp_close(void) {
    if (listener) { tcp_close(listener); listener=NULL; }
    if (client) { tcp_close(client); client=NULL; }
    for (int i=0;i<4;i++) step();
    if (server) { tcp_close(server); server=NULL; }
    for (int i=0;i<4;i++) step();
    tap=NULL;
}
