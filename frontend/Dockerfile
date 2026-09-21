FROM node:20-alpine

WORKDIR /app

# Installed before the rest of the source so this layer is cached unless
# package.json/package-lock.json change.
COPY package.json package-lock.json ./
RUN npm install

COPY . .

EXPOSE 5173

# --host 0.0.0.0 is required: Vite's dev server binds to localhost only by default,
# which would be unreachable from outside the container.
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]
