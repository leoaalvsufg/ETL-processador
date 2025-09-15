from flask import Flask, request, render_template, session, jsonify, make_response, redirect, url_for
import pandas as pd
import os
from werkzeug.utils import secure_filename
import io
import json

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