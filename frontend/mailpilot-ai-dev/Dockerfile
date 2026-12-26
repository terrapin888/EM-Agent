FROM node:22-alpine

WORKDIR /app

COPY frontend/mailpilot-ai-dev/package*.json ./
RUN npm ci

COPY frontend/mailpilot-ai-dev/ ./

ARG VITE_API_BASE_URL=http://localhost:5001
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}

RUN npm run build

EXPOSE 5173

CMD ["npx", "vite", "preview", "--host", "0.0.0.0", "--port", "5173", "--strictPort"]
