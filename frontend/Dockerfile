FROM nginx:alpine

# Remove default config
RUN rm /etc/nginx/conf.d/default.conf

# Copy our config and static files
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY index.html how-it-works.html styles.css app.js /usr/share/nginx/html/

EXPOSE 80
