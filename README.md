# Nexus

Nexus é um dispositivo IoT reconfigurável via IA (LLM). O projeto consiste em um "Cérebro" (backend Python) que processa as requisições e comandos, e uma "Interface" (Frontend Web/React) que renderiza a UI dinamicamente.

---

## 🛠️ Pré-requisitos
Para rodar este projeto do zero, você precisará de:
*   **Node.js** (versão LTS recomendada, ex: v18+ ou v20+)
*   **Python** (versão 3.10 ou superior)
*   **Chave de API do Google Gemini**

---

## 📦 Configuração Inicial (Setup do Zero)

O projeto é um monorepo que contém aplicações React (no diretório `apps/`) e um servidor Python (no diretório `services/`). Siga os passos abaixo para configurar tudo:

### 1. Instalar Dependências do Frontend (Node.js)
**Importante:** Você deve rodar este comando na raiz do projeto (`/nexus`), e não dentro das pastas individuais, para que o Tailwind e os plugins compartilhados funcionem corretamente:
```bash
npm install
```

### 2. Configurar o Backend (Python)
Abra uma **nova aba no terminal** e navegue para a pasta do Cérebro (Core):
```bash
cd services/nexus-core
```

Crie um ambiente virtual para instalar as dependências de forma isolada:
```bash
python -m venv venv
```

Ative o ambiente virtual:
*   **Windows:** `venv\Scripts\activate`
*   **Linux/Mac:** `source venv/bin/activate`

Instale os pacotes Python necessários (dentro do venv):
```bash
pip install -r requirements.txt
```

> [!TIP]
> **No Linux (Arch/Fedora/etc):** Se receber o erro `externally-managed-environment`, é porque você esqueceu de ativar o `venv`. Certifique-se de que o nome `(venv)` aparece no seu terminal.

### 3. Configurar Variáveis de Ambiente
Ainda na pasta `services/nexus-core`, faça uma cópia do arquivo de exemplo:
```bash
cp .env.example .env
```
*(No Windows, você pode simplesmente copiar e colar o arquivo no Explorador de Arquivos e renomeá-lo para `.env` se preferir)*

Abra o arquivo `.env` gerado e coloque a sua chave do Google Gemini:
```env
GEMINI_API_KEY=sua_chave_real_aqui
```

---

## 🚀 Como Iniciar o Projeto (Rodar no Dia a Dia)

Para que o Nexus funcione, você precisará levantar 3 terminais separados (um para cada parte do projeto).

### Terminal 1: O Cérebro (Backend Python)
O backend é responsável por receber os comandos, rodar a IA (Gemini) e enviar a interface pro Frontend via Socket.IO.
1. Abra um terminal na pasta `services/nexus-core`
2. Ative o ambiente virtual (ex: `venv\Scripts\activate`)
3. Inicie o servidor:
```bash
python main.py
```
*(Você verá a mensagem: `Starting Nexus Core ASGI Server on port 8000...`)*

> [!IMPORTANT]
> Se der erro de `ModuleNotFoundError`, rode `./venv/bin/python main.py` para garantir que está usando o ambiente correto.

### Terminal 2: O Dispositivo (Tela do IoT)
Esta é a tela "vazia" que será preenchida e reconfigurada pela IA dinamicamente.
1. Abra um novo terminal na raiz do projeto (`/nexus`)
2. Navegue para a pasta do device:
```bash
cd apps/device
```
3. Inicie o Vite:
```bash
npm run dev
```

### Terminal 3: O Controlador (App Desktop)
Esta é a interface de comunicação onde os comandos descritivos são inseridos para a IA gerar a interface.
1. Abra um novo terminal na raiz do projeto (`/nexus`)
2. Navegue para a pasta do desktop:
```bash
cd apps/desktop
```
3. Inicie o Vite:
```bash
npm run dev
```

---

## 🧪 Como Testar
1. Acesse a URL do aplicativo **Controlador Desktop** (geralmente `http://localhost:5174`).
2. Acesse a URL do aplicativo **Dispositivo** em outra aba (geralmente `http://localhost:5173`).
3. No Controlador, preencha o campo de "Input do Usuário" (ex: "Quero um botão para registrar log do sistema").
4. Clique em "Enviar ao Nexus".
5. O botão aparecerá no lado "Aprovação Pendente" no Desktop e também no aplicativo do Dispositivo automaticamente!