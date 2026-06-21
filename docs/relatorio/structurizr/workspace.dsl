workspace "Estufa Inteligente" "Sistema IoT (simulado) de monitoramento ambiental e automacao de irrigacao em estufa." {

    model {
        operador = person "Operador da Estufa" "Acompanha o ambiente e a irrigacao e ajusta parametros." "Person"

        estufa = softwareSystem "Estufa Inteligente" "Coleta, trata e armazena dados de sensores e automatiza a irrigacao." {

            simulator = container "Simulator" "Simula sensores (ruido, deriva, lacunas, outliers) e publica leituras via MQTT." "Python" "Edge"

            mosquitto = container "Broker MQTT" "Transporte publish/subscribe das leituras (raw e clean)." "Eclipse Mosquitto" "Fog"

            preprocessor = container "Preprocessor" "Pre-processa as leituras e republica o dado tratado; grava as series no banco." "Python" "Fog" {
                subscriber = component "MQTT Subscriber" "Assina greenhouse/+/raw e desserializa as leituras (Pydantic)." "paho-mqtt"
                buffer = component "Janela Deslizante" "Mantem as ultimas N leituras por dispositivo." "collections.deque"
                pipeline = component "Pipeline de Pre-processamento" "Validacao -> Hampel -> imputacao -> filtragem." "greenhouse_common.pipeline"
                writer = component "Gravador InfluxDB" "Escreve as leituras raw/clean no banco de series." "influxdb-client"
                publisher = component "MQTT Publisher" "Republica a leitura tratada em .../clean." "paho-mqtt"
            }

            actuator = container "Atuador de Irrigacao" "Reage a leitura tratada (.../clean), decide e aciona a irrigacao; registra a decisao." "Python" "Fog"

            influxdb = container "Banco de Series Temporais" "Armazena leituras raw/clean e o historico de irrigacao (retencao 90 d)." "InfluxDB 2.x" "Cloud,Database"

            api = container "API REST" "Expoe as series tratadas e as decisoes de irrigacao." "Python, FastAPI" "Cloud"

            grafana = container "Dashboards" "Visualizacao em tempo real das series e da irrigacao." "Grafana" "Cloud"
        }

        # --- Relacionamentos de contexto / containers ---
        operador -> grafana "Acompanha os paineis" "HTTPS"
        operador -> api "Consulta dados" "HTTPS/JSON"

        simulator -> mosquitto "Publica leituras brutas (greenhouse/+/raw)" "MQTT"
        mosquitto -> preprocessor "Entrega leituras brutas" "MQTT"
        preprocessor -> mosquitto "Publica leituras tratadas (.../clean)" "MQTT"
        preprocessor -> influxdb "Grava leituras raw/clean" "HTTP (line protocol)"
        mosquitto -> actuator "Entrega leitura tratada (.../clean)" "MQTT"
        actuator -> influxdb "Registra a decisao de irrigacao" "HTTP (line protocol)"
        api -> influxdb "Consulta series (Flux)" "HTTP"
        grafana -> influxdb "Consulta series (Flux)" "HTTP"

        # --- Relacionamentos entre componentes do preprocessor ---
        mosquitto -> subscriber "Entrega leitura bruta" "MQTT"
        subscriber -> buffer "Adiciona leitura"
        buffer -> pipeline "Fornece janela (DataFrame)"
        pipeline -> writer "Leitura tratada (raw + clean)"
        writer -> influxdb "Escreve as leituras" "HTTP (line protocol)"
        pipeline -> publisher "Leitura tratada"
        publisher -> mosquitto "Publica tratada (.../clean)" "MQTT"
    }

    views {
        systemContext estufa "context" "Contexto (C4 nivel 1): quem usa o sistema e com o que ele se relaciona." {
            include *
            autolayout lr
        }

        container estufa "containers" "Containers (C4 nivel 2): edge -> fog -> cloud." {
            include *
            autolayout lr
        }

        component preprocessor "components" "Componentes (C4 nivel 3) do nucleo de pre-processamento." {
            include *
            autolayout tb
        }

        dynamic estufa "flow" "Fluxo de uma leitura: aquisicao -> tratamento -> atuacao." {
            simulator -> mosquitto "1. Publica leitura bruta (.../raw)"
            mosquitto -> preprocessor "2. Entrega a leitura bruta"
            preprocessor -> influxdb "3. Grava as leituras raw + clean"
            preprocessor -> mosquitto "4. Publica leitura tratada (.../clean)"
            mosquitto -> actuator "5. Entrega leitura tratada"
            actuator -> influxdb "6. Registra a decisao de irrigacao"
            autolayout tb
        }

        styles {
            element "Person" {
                shape Person
                background #08427b
                color #ffffff
            }
            element "Software System" {
                background #1168bd
                color #ffffff
            }
            element "Container" {
                background #438dd5
                color #ffffff
            }
            element "Component" {
                background #85bbf0
                color #000000
            }
            element "Edge" {
                background #2e7d32
                color #ffffff
            }
            element "Fog" {
                background #e65100
                color #ffffff
            }
            element "Cloud" {
                background #6a1b9a
                color #ffffff
            }
            element "Database" {
                shape Cylinder
            }
        }
    }
}
