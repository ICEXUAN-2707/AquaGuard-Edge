/* Diagnostic-only Mosquitto v5 plugin. Does not mutate message or ACL data.
 * IN/OUT are plugin boundaries, not kernel receive/send timestamps.
 * Compile locally against the already-installed broker development headers.
 */
#include <windows.h>
#include <stdio.h>
#include <string.h>
#include <ctype.h>
/* Only broker/plugin APIs are needed. The umbrella client/common header in
 * this SDK also imports an unbundled cJSON header, unrelated to this probe. */
#include <mosquitto/broker.h>
#define MOSQUITTO_H
#include <mosquitto/broker_plugin.h>

static FILE *trace_file;
static LARGE_INTEGER frequency;
static mosquitto_plugin_id_t *plugin_id;

static int message_event(int event, void *event_data, void *userdata)
{
    LARGE_INTEGER stamp, decoded;
    struct mosquitto_evt_message *message = event_data;
    const unsigned char *bytes = message->payload;
    const char key[] = "\"observation_id\"";
    char identity[65];
    size_t index, position, size = message->payloadlen;
    (void)userdata;
    QueryPerformanceCounter(&stamp);
    if(!trace_file || !bytes || !message->topic || strcmp(message->topic,"prototype/aquaguard/layerprobe01/observation")) return MOSQ_ERR_SUCCESS;
    for(index=0; index+sizeof(key)-1<size; index++){
        if(memcmp(bytes+index,key,sizeof(key)-1)) continue;
        position=index+sizeof(key)-1;
        while(position<size && isspace(bytes[position])) position++;
        if(position>=size || bytes[position++]!=':') continue;
        while(position<size && isspace(bytes[position])) position++;
        if(position>=size || bytes[position++]!='"' || position+64>=size) continue;
        for(index=0; index<64 && isxdigit(bytes[position+index]); index++) identity[index]=(char)bytes[position+index];
        if(index!=64 || bytes[position+64]!='"') return MOSQ_ERR_SUCCESS;
        identity[64]='\0';QueryPerformanceCounter(&decoded);
        fprintf(trace_file,"{\"kind\":\"%s\",\"observation_id\":\"%s\",\"qpc\":%lld,\"frequency\":%lld,\"decode_ticks\":%lld}\n",event==MOSQ_EVT_MESSAGE_IN?"broker_in":"broker_out",identity,(long long)stamp.QuadPart,(long long)frequency.QuadPart,(long long)(decoded.QuadPart-stamp.QuadPart));
        return MOSQ_ERR_SUCCESS;
    }
    return MOSQ_ERR_SUCCESS;
}

static int tick_event(int event, void *event_data, void *userdata)
{
    (void)event;(void)event_data;(void)userdata;
    if(trace_file) fflush(trace_file);
    return MOSQ_ERR_SUCCESS;
}

mosq_plugin_EXPORT int mosquitto_plugin_version(int count, const int *versions)
{
    int index;
    for(index=0; index<count; index++) if(versions[index]==5) return 5;
    return -1;
}

mosq_plugin_EXPORT int mosquitto_plugin_init(mosquitto_plugin_id_t *identifier, void **userdata, struct mosquitto_opt *options, int count)
{
    int index, rc;
    const char *path=NULL;
    (void)userdata;plugin_id=identifier;
    for(index=0; index<count; index++) if(!strcmp(options[index].key,"trace_file")) path=options[index].value;
    if(!path || !QueryPerformanceFrequency(&frequency)) return MOSQ_ERR_INVAL;
    trace_file=fopen(path,"wb");if(!trace_file) return MOSQ_ERR_INVAL;
    setvbuf(trace_file,NULL,_IOFBF,65536);
    rc=mosquitto_callback_register(identifier,MOSQ_EVT_MESSAGE_IN,message_event,NULL,NULL);
    if(!rc) rc=mosquitto_callback_register(identifier,MOSQ_EVT_MESSAGE_OUT,message_event,NULL,NULL);
    if(!rc) rc=mosquitto_callback_register(identifier,MOSQ_EVT_TICK,tick_event,NULL,NULL);
    if(rc){fclose(trace_file);trace_file=NULL;}
    return rc;
}

mosq_plugin_EXPORT int mosquitto_plugin_cleanup(void *userdata, struct mosquitto_opt *options, int count)
{
    (void)userdata;(void)options;(void)count;
    mosquitto_callback_unregister(plugin_id,MOSQ_EVT_MESSAGE_IN,message_event,NULL);
    mosquitto_callback_unregister(plugin_id,MOSQ_EVT_MESSAGE_OUT,message_event,NULL);
    mosquitto_callback_unregister(plugin_id,MOSQ_EVT_TICK,tick_event,NULL);
    if(trace_file){fclose(trace_file);trace_file=NULL;}
    return MOSQ_ERR_SUCCESS;
}
