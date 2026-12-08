# Imagen de desarrollo de la web pública (React + Vite).
# Sirve con hot-reload; el código real se monta como volumen desde compose.yaml.
FROM node:22-alpine

WORKDIR /app

# Dependencias primero: así Docker cachea esta capa mientras no cambie package.json
COPY package.json package-lock.json ./
RUN npm install

# Copiamos el resto por si se construye sin volúmenes (en compose se monta encima)
COPY . .

EXPOSE 5173

# --host hace que Vite escuche en 0.0.0.0 y sea accesible desde fuera del contenedor
CMD ["npm", "run", "dev", "--", "--host"]
