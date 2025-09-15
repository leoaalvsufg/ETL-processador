from flask import Flask, request, render_template, session, jsonify, make_response, redirect, url_for
import pandas as pd
import os
from werkzeug.utils import secure_filename
import io
import json
import re
from datetime import datetime

app = Flask(__name__)
app.secret_key = os.urandom(24)
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024  # 50MB limit
app.config['CACHE-CONTROL'] = 'no-cache'

# Garantir que o diretório de upload existe
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

ALLOWED_EXTENSIONS = {'csv', 'txt', 'tsv'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@app.route('/')
def index():
    # Limpar sessão anterior
    session.clear()
    return render_template('upload.html')

@app.route('/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        return render_template('upload.html', error="Nenhum arquivo selecionado")
    
    file = request.files['file']
    if file.filename == '' or file.filename is None or not allowed_file(file.filename):
        return render_template('upload.html', error="Arquivo inválido. Use apenas arquivos CSV, TXT ou TSV")
    
    filename = secure_filename(file.filename)
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    file.save(filepath)
    
    # Armazenar informações na sessão
    session['uploaded_file'] = filepath
    session['original_filename'] = filename
    
    return redirect(url_for('configure_processing'))

@app.route('/configure')
def configure_processing():
    if 'uploaded_file' not in session:
        return redirect(url_for('index'))
    
    filename = session.get('original_filename', 'arquivo')
    return render_template('configure.html', filename=filename)

@app.route('/preview', methods=['POST'])
def preview_data():
    """AJAX endpoint para preview dos dados com diferentes delimitadores"""
    filepath = session.get('uploaded_file')
    if not filepath or not os.path.exists(filepath):
        return jsonify({'error': 'Arquivo não encontrado'})
    
    delimiter_map = {
        'comma': ',',
        'semicolon': ';',
        'tab': '\t',
        'pipe': '|'
    }
    
    data = request.get_json() or {}
    delimiter_key = data.get('delimiter', 'comma')
    delimiter = delimiter_map.get(delimiter_key, ',')
    has_header = data.get('has_header', True)
    encoding = data.get('encoding', 'utf-8')
    
    try:
        # Tentar diferentes encodings se UTF-8 falhar
        encodings_to_try = [encoding, 'utf-8', 'latin-1', 'iso-8859-1', 'cp1252']
        df = None
        used_encoding = encoding
        
        for enc in encodings_to_try:
            try:
                df = pd.read_csv(
                    filepath,
                    sep=delimiter,
                    header=0 if has_header else None,
                    encoding=enc,
                    nrows=10  # Apenas primeiras 10 linhas para preview
                )
                used_encoding = enc
                break
            except UnicodeDecodeError:
                continue
        
        if df is None:
            return jsonify({'error': 'Não foi possível decodificar o arquivo com nenhum encoding padrão'})
        
        # Se não tem cabeçalho, criar nomes padrão para as colunas
        if not has_header:
            df.columns = [f'Coluna_{i+1}' for i in range(len(df.columns))]
        
        preview_data = {
            'columns': list(df.columns),
            'data': df.head(5).to_dict('records'),
            'shape': df.shape,
            'encoding_used': used_encoding,
            'dtypes': df.dtypes.astype(str).to_dict()
        }
        return jsonify(preview_data)
        
    except Exception as e:
        return jsonify({'error': f'Erro ao processar arquivo: {str(e)}'})

@app.route('/process', methods=['POST'])
def process_data():
    filepath = session.get('uploaded_file')
    if not filepath or not os.path.exists(filepath):
        return render_template('upload.html', error="Arquivo não encontrado")
    
    delimiter_map = {
        'comma': ',',
        'semicolon': ';',
        'tab': '\t',
        'pipe': '|'
    }
    
    # Configurações do formulário
    delimiter_key = request.form.get('delimiter', 'comma')
    delimiter = delimiter_map.get(delimiter_key, ',')
    has_header = request.form.get('has_header') == 'on'
    encoding = request.form.get('encoding', 'utf-8')
    selected_columns = request.form.getlist('selected_columns')
    column_order = request.form.getlist('column_order')
    
    # Configurações de formato de dados
    date_columns = request.form.getlist('date_columns')
    numeric_columns = request.form.getlist('numeric_columns')
    
    try:
        # Carregar dados com configurações especificadas
        encodings_to_try = [encoding, 'utf-8', 'latin-1', 'iso-8859-1', 'cp1252']
        df = None
        used_encoding = encoding
        
        for enc in encodings_to_try:
            try:
                df = pd.read_csv(
                    filepath,
                    sep=delimiter,
                    header=0 if has_header else None,
                    encoding=enc
                )
                used_encoding = enc
                break
            except UnicodeDecodeError:
                continue
                
        if df is None:
            return render_template('configure.html', 
                                 filename=session.get('original_filename'),
                                 error='Erro de encoding')
        
        # Se não tem cabeçalho, criar nomes padrão
        if not has_header:
            df.columns = [f'Coluna_{i+1}' for i in range(len(df.columns))]
        
        # Aplicar seleção de colunas se especificada
        if selected_columns:
            df = df[selected_columns]
        
        # Aplicar ordem personalizada das colunas
        if column_order and all(col in df.columns for col in column_order):
            remaining_cols = [col for col in df.columns if col not in column_order]
            df = df[column_order + remaining_cols]
        
        # Aplicar formatação de dados
        # Converter colunas de data
        for col in date_columns:
            if col in df.columns:
                try:
                    df[col] = pd.to_datetime(df[col], errors='coerce')
                except:
                    pass
        
        # Converter colunas numéricas
        for col in numeric_columns:
            if col in df.columns:
                try:
                    df[col] = pd.to_numeric(df[col], errors='coerce')
                except:
                    pass
        
        # Sempre salvar dados processados como arquivo temporário (nunca na sessão)
        import uuid
        temp_filename = f"processed_{uuid.uuid4().hex}_{session.get('original_filename', 'data.csv')}"
        temp_file = os.path.join(app.config['UPLOAD_FOLDER'], temp_filename)
        df.to_csv(temp_file, index=False)
        
        # Armazenar apenas referência do arquivo na sessão
        session['processed_file'] = temp_file
        session['processed_columns'] = list(df.columns)
        session['data_shape'] = list(df.shape)
        session['encoding_used'] = used_encoding
        
        return render_template('results.html', 
                             preview_data=df.head(50),
                             columns=list(df.columns),
                             shape=df.shape,
                             encoding=used_encoding)
    
    except Exception as e:
        return render_template('configure.html', 
                             filename=session.get('original_filename'),
                             error=f'Erro ao processar dados: {str(e)}')

@app.route('/results')
def view_results():
    if 'processed_file' not in session:
        return redirect(url_for('index'))
    
    try:
        # Sempre carregar dados de arquivo temporário
        if 'processed_file' in session:
            temp_file = session['processed_file']
            if os.path.exists(temp_file):
                df = pd.read_csv(temp_file)
            else:
                return redirect(url_for('index'))
        else:
            return redirect(url_for('index'))
        
        return render_template('results.html',
                             preview_data=df.head(50),
                             columns=session.get('processed_columns', []),
                             shape=session.get('data_shape', (0, 0)),
                             encoding=session.get('encoding_used', 'utf-8'))
                             
    except Exception as e:
        return render_template('upload.html', error=f'Erro ao visualizar resultados: {str(e)}')

@app.route('/download')
def download_processed():
    """Download dos dados processados como CSV"""
    try:
        # Sempre carregar dados de arquivo temporário  
        if 'processed_file' in session:
            temp_file = session['processed_file']
            if os.path.exists(temp_file):
                df = pd.read_csv(temp_file)
            else:
                return "Arquivo processado não encontrado", 404
        else:
            return redirect(url_for('index'))
        
        # Proteção contra CSV formula injection
        df_safe = df.copy()
        for col in df_safe.select_dtypes(include=['object']).columns:
            df_safe[col] = df_safe[col].astype(str).apply(
                lambda x: "'" + x if x.startswith(('=', '+', '-', '@')) else x
            )
        
        # Criar resposta CSV
        output = io.StringIO()
        df_safe.to_csv(output, index=False, encoding='utf-8')
        csv_data = output.getvalue()
        
        response = make_response(csv_data)
        response.headers["Content-Disposition"] = f"attachment; filename=dados_processados_{session.get('original_filename', 'dados.csv')}"
        response.headers["Content-type"] = "text/csv; charset=utf-8"
        response.headers["Cache-Control"] = "no-cache"
        
        return response
        
    except Exception as e:
        return f"Erro ao gerar download: {str(e)}", 500

@app.route('/sql-config')
def sql_config():
    """Página de configuração para geração de SQL"""
    if 'processed_file' not in session:
        return redirect(url_for('index'))
    
    columns = session.get('processed_columns', [])
    shape = session.get('data_shape', (0, 0))
    
    return render_template('sql-config.html',
                         columns=columns,
                         shape=shape)

@app.route('/generate-sql', methods=['POST'])
def generate_sql():
    """Gerar e baixar arquivo SQL"""
    if 'processed_file' not in session:
        return redirect(url_for('index'))
    
    try:
        # Carregar dados processados
        temp_file = session['processed_file']
        if not os.path.exists(temp_file):
            return "Arquivo processado não encontrado", 404
        
        df = pd.read_csv(temp_file)
        
        # Parâmetros de configuração
        table_name = request.form.get('table_name', 'dados_processados')
        sql_dialect = request.form.get('sql_dialect', 'ansi')
        create_table = request.form.get('create_table') == 'on'
        drop_table = request.form.get('drop_table') == 'on'
        insert_mode = request.form.get('insert_mode', 'insert')
        batch_size = int(request.form.get('batch_size', 100))
        add_comments = request.form.get('add_comments') == 'on'
        
        # Validar nome da tabela e configurações
        if not re.match(r'^[a-zA-Z_][a-zA-Z0-9_]*$', table_name):
            return render_template('sql-config.html',
                                 columns=session.get('processed_columns', []),
                                 shape=session.get('data_shape', (0, 0)),
                                 error='Nome da tabela inválido')
        
        if batch_size <= 0 or batch_size > 1000:
            return render_template('sql-config.html',
                                 columns=session.get('processed_columns', []),
                                 shape=session.get('data_shape', (0, 0)),
                                 error='Tamanho do lote deve ser entre 1 e 1000')
        
        # Validar modo de inserção para o dialeto
        valid_modes = get_valid_insert_modes(sql_dialect)
        if insert_mode not in valid_modes:
            return render_template('sql-config.html',
                                 columns=session.get('processed_columns', []),
                                 shape=session.get('data_shape', (0, 0)),
                                 error=f'Modo de inserção "{insert_mode}" não suportado para {sql_dialect}')
        
        # Gerar SQL
        sql_content = generate_sql_content(df, table_name, sql_dialect, 
                                         create_table, drop_table, insert_mode,
                                         batch_size, add_comments)
        
        # Criar resposta de download
        response = make_response(sql_content)
        filename = f"{table_name}_{sql_dialect}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.sql"
        response.headers["Content-Disposition"] = f"attachment; filename={filename}"
        response.headers["Content-type"] = "application/sql"
        response.headers["Cache-Control"] = "no-cache"
        
        return response
        
    except Exception as e:
        return render_template('sql-config.html',
                             columns=session.get('processed_columns', []),
                             shape=session.get('data_shape', (0, 0)),
                             error=f'Erro ao gerar SQL: {str(e)}')

def get_valid_insert_modes(dialect):
    """Retornar modos de inserção válidos para cada dialeto"""
    modes = {
        'ansi': ['insert'],
        'mysql': ['insert', 'insert_ignore', 'replace'],
        'postgresql': ['insert', 'upsert'],
        'sqlite': ['insert', 'insert_ignore', 'replace'],
        'sqlserver': ['insert'],  # MERGE removido - não implementado
        'oracle': ['insert']      # MERGE removido - não implementado
    }
    return modes.get(dialect, ['insert'])

def generate_sql_content(df, table_name, dialect, create_table, drop_table, 
                        insert_mode, batch_size, add_comments):
    """Gerar conteúdo SQL baseado nos parâmetros"""
    sql_parts = []
    
    if add_comments:
        sql_parts.append(f"-- SQL gerado automaticamente em {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        sql_parts.append(f"-- Tabela: {table_name}")
        sql_parts.append(f"-- Dialeto: {dialect.upper()}")
        sql_parts.append(f"-- Registros: {len(df)}")
        sql_parts.append("")
    
    # DROP TABLE se solicitado
    if drop_table:
        if dialect in ['mysql', 'postgresql', 'sqlite']:
            sql_parts.append(f"DROP TABLE IF EXISTS {quote_identifier(table_name, dialect)};")
        elif dialect == 'sqlserver':
            sql_parts.append(f"IF OBJECT_ID('{table_name}', 'U') IS NOT NULL DROP TABLE {quote_identifier(table_name, dialect)};")
        elif dialect == 'oracle':
            sql_parts.append(f"DROP TABLE {quote_identifier(table_name, dialect)} CASCADE CONSTRAINTS;")
        else:  # ansi - usar sintaxe padrão sem IF EXISTS
            sql_parts.append(f"-- DROP TABLE {quote_identifier(table_name, dialect)};  -- Descomente se necessário")
        sql_parts.append("")
    
    # CREATE TABLE se solicitado
    if create_table:
        create_sql = generate_create_table_sql(df, table_name, dialect, add_comments)
        sql_parts.append(create_sql)
        sql_parts.append("")
    
    # INSERT statements
    if add_comments:
        sql_parts.append(f"-- Inserção de dados ({len(df)} registros)")
    
    insert_sql = generate_insert_sql(df, table_name, dialect, insert_mode, batch_size)
    sql_parts.extend(insert_sql)
    
    if add_comments:
        sql_parts.append("")
        sql_parts.append("-- Fim do script")
    
    return "\n".join(sql_parts)

def generate_create_table_sql(df, table_name, dialect, add_comments):
    """Gerar SQL CREATE TABLE"""
    columns_sql = []
    
    for col in df.columns:
        col_type = infer_sql_type(df[col], dialect)
        quoted_col = quote_identifier(col, dialect)
        columns_sql.append(f"    {quoted_col} {col_type}")
    
    if add_comments:
        table_sql = f"-- Estrutura da tabela {table_name}\n"
    else:
        table_sql = ""
    
    quoted_table = quote_identifier(table_name, dialect)
    table_sql += f"CREATE TABLE {quoted_table} (\n"
    table_sql += ",\n".join(columns_sql)
    table_sql += "\n);"
    
    return table_sql

def generate_insert_sql(df, table_name, dialect, insert_mode, batch_size):
    """Gerar SQL INSERT statements"""
    sql_parts = []
    quoted_table = quote_identifier(table_name, dialect)
    quoted_columns = [quote_identifier(col, dialect) for col in df.columns]
    columns_list = f"({', '.join(quoted_columns)})"
    
    # Preparar comando INSERT baseado no modo
    if insert_mode == 'insert_ignore' and dialect == 'mysql':
        insert_cmd = f"INSERT IGNORE INTO {quoted_table} {columns_list} VALUES"
    elif insert_mode == 'insert_ignore' and dialect == 'sqlite':
        insert_cmd = f"INSERT OR IGNORE INTO {quoted_table} {columns_list} VALUES"
    elif insert_mode == 'replace' and dialect in ['mysql', 'sqlite']:
        if dialect == 'mysql':
            insert_cmd = f"REPLACE INTO {quoted_table} {columns_list} VALUES"
        else:  # sqlite
            insert_cmd = f"INSERT OR REPLACE INTO {quoted_table} {columns_list} VALUES"
    elif insert_mode == 'upsert' and dialect == 'postgresql':
        insert_cmd = f"INSERT INTO {quoted_table} {columns_list} VALUES"
        # UPSERT será adicionado depois
    else:
        insert_cmd = f"INSERT INTO {quoted_table} {columns_list} VALUES"
    
    # Processar dados em lotes
    for i in range(0, len(df), batch_size):
        batch = df.iloc[i:i + batch_size]
        values_list = []
        
        for _, row in batch.iterrows():
            values = []
            for col in df.columns:
                value = row[col]
                values.append(format_sql_value(value, dialect))
            values_list.append(f"({', '.join(values)})")
        
        batch_sql = f"{insert_cmd}\n    " + ",\n    ".join(values_list) + ";"
        
        # Adicionar cláusulas específicas do dialeto
        if insert_mode == 'upsert' and dialect == 'postgresql':
            # AVISO: UPSERT requer uma constraint UNIQUE ou PRIMARY KEY
            batch_sql = batch_sql[:-1]  # Remove semicolon
            batch_sql += f"\n-- AVISO: Este UPSERT assume que {quoted_columns[0]} é chave única";
            batch_sql += f"\n-- Se não houver constraint UNIQUE/PRIMARY KEY, este comando falhará";
            batch_sql += f"\nON CONFLICT ({quoted_columns[0]}) DO NOTHING;"
        
        sql_parts.append(batch_sql)
    
    return sql_parts

def quote_identifier(identifier, dialect):
    """Colocar aspas nos identificadores baseado no dialeto com escape adequado"""
    # Sanitizar nome de identificador para caracteres seguros
    safe_identifier = re.sub(r'[^a-zA-Z0-9_]', '_', str(identifier))
    if not re.match(r'^[a-zA-Z_]', safe_identifier):
        safe_identifier = 'col_' + safe_identifier
    
    if dialect == 'mysql':
        # Escapar backticks internos
        escaped = safe_identifier.replace('`', '``')
        return f"`{escaped}`"
    elif dialect == 'postgresql':
        # Escapar aspas duplas internas
        escaped = safe_identifier.replace('"', '""')
        return f'"{escaped}"'
    elif dialect == 'sqlserver':
        # Escapar colchetes internos
        escaped = safe_identifier.replace(']', ']]')
        return f"[{escaped}]"
    elif dialect == 'oracle':
        # Escapar aspas duplas internas e converter para uppercase
        escaped = safe_identifier.upper().replace('"', '""')
        return f'"{escaped}"'
    else:  # ansi, sqlite
        escaped = safe_identifier.replace('"', '""')
        return f'"{escaped}"'

def infer_sql_type(series, dialect):
    """Inferir tipo SQL baseado na série pandas com melhor precisão"""
    import pandas.api.types as types
    
    # Verificar se é datetime
    if types.is_datetime64_any_dtype(series):
        if dialect == 'mysql':
            return 'DATETIME'
        elif dialect == 'postgresql':
            return 'TIMESTAMP'
        elif dialect == 'sqlserver':
            return 'DATETIME2'
        elif dialect == 'oracle':
            return 'TIMESTAMP'
        else:  # ansi, sqlite
            return 'TIMESTAMP'
    
    # Verificar se é inteiro
    elif types.is_integer_dtype(series):
        # Verificar tamanho do inteiro
        max_val = series.abs().max() if not series.empty else 0
        if pd.isna(max_val) or max_val <= 2147483647:  # 32-bit int
            if dialect == 'mysql':
                return 'INT'
            elif dialect == 'postgresql':
                return 'INTEGER'
            elif dialect == 'sqlserver':
                return 'INT'
            elif dialect == 'oracle':
                return 'NUMBER(10)'
            else:  # ansi, sqlite
                return 'INTEGER'
        else:  # big int needed
            if dialect == 'mysql':
                return 'BIGINT'
            elif dialect == 'postgresql':
                return 'BIGINT'
            elif dialect == 'sqlserver':
                return 'BIGINT'
            elif dialect == 'oracle':
                return 'NUMBER(19)'
            else:  # ansi, sqlite
                return 'BIGINT'
    
    # Verificar se é float
    elif types.is_float_dtype(series):
        # Tentar inferir precisão baseada nos dados
        if not series.empty:
            # Calcular precisão decimal necessária
            str_values = series.dropna().astype(str)
            decimal_places = str_values.str.split('.').str[1].str.len()
            max_decimal = decimal_places.max() if not decimal_places.empty else 2
            max_decimal = min(max(max_decimal, 2), 6)  # Entre 2 e 6 casas decimais
            
            total_digits = max(10, max_decimal + 4)
        else:
            max_decimal = 2
            total_digits = 10
            
        if dialect == 'mysql':
            return f'DECIMAL({total_digits},{max_decimal})'
        elif dialect == 'postgresql':
            return f'NUMERIC({total_digits},{max_decimal})'
        elif dialect == 'sqlserver':
            return f'DECIMAL({total_digits},{max_decimal})'
        elif dialect == 'oracle':
            return f'NUMBER({total_digits},{max_decimal})'
        else:  # ansi, sqlite
            return f'DECIMAL({total_digits},{max_decimal})'
    
    # Verificar se é boolean
    elif types.is_bool_dtype(series):
        if dialect == 'mysql':
            return 'TINYINT(1)'
        elif dialect == 'postgresql':
            return 'BOOLEAN'
        elif dialect == 'sqlserver':
            return 'BIT'
        elif dialect == 'oracle':
            return 'NUMBER(1)'
        else:  # ansi, sqlite
            return 'BOOLEAN'
    
    # Tipo texto (padrão)
    else:
        if not series.empty:
            max_length = series.astype(str).str.len().max()
            if pd.isna(max_length):
                max_length = 50
        else:
            max_length = 50
        
        # Usar um tamanho adequado baseado nos dados
        if max_length <= 255:
            text_length = max(50, min(255, int(max_length * 1.5)))
        elif max_length <= 65535:
            text_length = 'TEXT'
        else:
            text_length = 'LONGTEXT'
        
        if isinstance(text_length, int):
            if dialect == 'mysql':
                return f'VARCHAR({text_length})'
            elif dialect == 'postgresql':
                return f'VARCHAR({text_length})'
            elif dialect == 'sqlserver':
                return f'NVARCHAR({text_length})'
            elif dialect == 'oracle':
                return f'VARCHAR2({text_length})'
            else:  # ansi, sqlite
                return f'VARCHAR({text_length})'
        else:
            # Para campos de texto longos
            if dialect == 'mysql':
                return 'TEXT'
            elif dialect == 'postgresql':
                return 'TEXT'
            elif dialect == 'sqlserver':
                return 'NTEXT'
            elif dialect == 'oracle':
                return 'CLOB'
            else:  # ansi, sqlite
                return 'TEXT'

def format_sql_value(value, dialect):
    """Formatar valor para SQL com escape adequado"""
    if pd.isna(value) or value is None:
        return 'NULL'
    
    if isinstance(value, (int, float)):
        if pd.isna(value):
            return 'NULL'
        # Verificar se é infinito ou NaN
        if pd.isinf(value) or pd.isna(value):
            return 'NULL'
        return str(value)
    
    if isinstance(value, bool):
        if dialect in ['mysql', 'sqlite']:
            return '1' if value else '0'
        else:
            return 'TRUE' if value else 'FALSE'
    
    # Verificar se é datetime/timestamp
    if hasattr(value, 'isoformat'):  # pandas Timestamp, datetime
        try:
            # Formatar como ISO 8601
            iso_value = value.isoformat()
            return f"'{iso_value}'"
        except:
            pass  # Fall back to string conversion
    
    # Tratar como string
    str_value = str(value)
    # Escapar caracteres perigosos
    str_value = str_value.replace('\\', '\\\\')
    str_value = str_value.replace("'", "''")
    str_value = str_value.replace('\r', '\\r')
    str_value = str_value.replace('\n', '\\n')
    str_value = str_value.replace('\t', '\\t')
    
    # Limitar tamanho para evitar SQL muito grande
    if len(str_value) > 8000:
        str_value = str_value[:8000]
    
    return f"'{str_value}'"

@app.route('/clear')
def clear_session():
    """Limpar sessão e arquivos temporários"""
    # Remover arquivos temporários
    if 'uploaded_file' in session:
        filepath = session['uploaded_file']
        if os.path.exists(filepath):
            os.remove(filepath)
    
    if 'processed_file' in session:
        temp_file = session['processed_file']
        if os.path.exists(temp_file):
            os.remove(temp_file)
    
    session.clear()
    return redirect(url_for('index'))

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=False)