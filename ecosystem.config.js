module.exports = {
  apps: [
    {
      name: 'vpn-shop-bot',
      script: 'main.py',
      interpreter: 'python3',
      cwd: __dirname,
      autorestart: true,
      max_restarts: 20,
      restart_delay: 5000,
      watch: false,
      env: {
        PYTHONUNBUFFERED: '1',
      },
      out_file: './bot.log',
      error_file: './bot-error.log',
    },
  ],
};
