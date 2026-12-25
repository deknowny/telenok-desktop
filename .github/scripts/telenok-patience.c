/* mthell's router alone, as Telenok's app starts it: prints "ready <port> <secret>", logs to stderr. */
#include "mthell_engine.h"
#include <stdio.h>
#include <unistd.h>

static void on_event(void *context, MTSessionHandle session, const MTEvent *event) {
	if (event->payload) {
		mthell_mt_buffer_free(event->payload);
	}
}

static void on_log(void *context, int32_t level, MTString message) {
	fprintf(stderr, "[%d] %.*s\n", (int)level, (int)message.length, (const char *)message.data);
}

int main(void) {
	MTEngine *engine = mthell_mt_engine_create(2, NULL, on_event, on_log);
	MTRouterConfig config = {0};
	MTRouterEndpoint endpoint = {0};
	if (!engine || !mthell_mt_router_start(engine, &config, &endpoint)) {
		return 1;
	}
	printf("ready %d ", (int)endpoint.port);
	for (size_t i = 0; i != sizeof(endpoint.secret); ++i) {
		printf("%02x", ((const unsigned char *)endpoint.secret)[i]);
	}
	printf("\n");
	fflush(stdout);
	while (getchar() != EOF) {
	}
	return 0;
}
