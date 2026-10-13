FROM nginx:1.28-alpine
COPY frontend/nginx.conf /etc/nginx/nginx.conf
COPY frontend/index.html frontend/styles.css frontend/app.js frontend/ui.mjs /usr/share/nginx/html/
USER 101
EXPOSE 8080
CMD ["nginx","-g","daemon off;"]
