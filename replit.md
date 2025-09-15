# CSV Data Processor

## Overview

This is a Flask-based web application for processing CSV, TXT, and TSV data files. The application provides an intuitive interface for users to upload delimited data files, configure processing parameters (delimiters, encoding, column selection), and download the processed results. The system handles file uploads with security measures, provides real-time data previews, and supports multiple encoding formats to handle international character sets.

## User Preferences

Preferred communication style: Simple, everyday language.

## System Architecture

### Frontend Architecture
- **Template Engine**: Jinja2 templates with Flask for server-side rendering
- **UI Framework**: Custom CSS with modern design patterns using flexbox/grid layouts
- **User Experience**: Multi-step workflow (upload → configure → process → results)
- **Client-side Interactivity**: JavaScript for dynamic data previews and form validation
- **Responsive Design**: Mobile-first approach with gradient backgrounds and modern styling

### Backend Architecture
- **Web Framework**: Flask with session-based state management
- **File Processing**: Pandas for CSV/data manipulation and analysis
- **Security**: Werkzeug secure filename handling and file type validation
- **Session Management**: Server-side sessions for maintaining user state across requests
- **File Storage**: Local filesystem storage in uploads directory
- **Error Handling**: Comprehensive validation for file types, sizes, and processing errors

### Data Processing Pipeline
- **File Upload**: Secure file handling with size limits (50MB) and extension validation
- **Configuration Phase**: User-selectable delimiters, encoding options, and column selection
- **Processing Engine**: Pandas-based data transformation and cleaning
- **Output Generation**: Processed CSV generation with download capability

### Security Measures
- **File Validation**: Restricted file extensions (CSV, TXT, TSV only)
- **Secure Filenames**: Werkzeug secure_filename for preventing path traversal
- **Session Security**: Random secret key generation for session management
- **Upload Limits**: File size restrictions to prevent resource exhaustion

## External Dependencies

### Core Dependencies
- **Flask**: Web framework for routing, templating, and HTTP handling
- **Pandas**: Data manipulation and analysis library for CSV processing
- **Werkzeug**: WSGI utilities for secure file handling

### File Format Support
- **CSV Files**: Comma-separated values with configurable delimiters
- **TSV Files**: Tab-separated values
- **TXT Files**: Plain text files with delimiter detection

### Encoding Support
- **UTF-8**: Primary encoding for international character support
- **Latin-1/ISO-8859-1**: Legacy encoding support for older files
- **Windows-1252**: Windows-specific encoding compatibility

### SQL Generation Feature (NEW)
- **Multi-Database Support**: Generate SQL for ANSI, MySQL, PostgreSQL, SQLite, SQL Server, and Oracle
- **Table Structure Generation**: Automatic CREATE TABLE with inferred data types
- **Data Insertion**: Configurable INSERT statements with batch processing
- **Advanced Options**: DROP TABLE, UPSERT/conflict resolution, custom batch sizes
- **Security**: Robust identifier escaping and value sanitization to prevent SQL injection
- **Type Inference**: Intelligent column type detection based on actual data content

### Browser Compatibility
- **Modern Browsers**: CSS Grid and Flexbox support required
- **File API**: HTML5 file input for client-side file selection
- **JavaScript**: ES5+ for dynamic preview functionality