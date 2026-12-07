export default {
  fetch(request, env) {
    const path = new URL(request.url).pathname;
    if (path.startsWith('/api/') || path.startsWith('/demo/') || ['/ready', '/health'].includes(path))
      return env.RBAC.fetch(request);
    return env.ASSETS.fetch(request);
  },
};
