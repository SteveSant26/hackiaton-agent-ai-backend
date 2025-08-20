"""Servicio para generar gráficos comparativos de compañías y guardarlos como imágenes."""

from __future__ import annotations

import io
import matplotlib.pyplot as plt
import matplotlib
import seaborn as sns
import pandas as pd
import numpy as np
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime
import base64

from application.mixins.logging_mixin import LoggingMixin
from domain.entities.file_entity import FileEntity
from domain.interfaces import IFile
from application.services.file_upload_service import FileUploadService
from dtos.response.user.user_response import UserBaseResponseDTO

# Configurar matplotlib para backend sin GUI
matplotlib.use('Agg')

# Configurar estilo
plt.style.use('seaborn-v0_8')
sns.set_palette("husl")


class ChartFile(IFile):
    """Wrapper para tratar datos de gráfico como un archivo."""
    
    def __init__(self, data: bytes, filename: str, content_type: str = "image/png"):
        self._data = data
        self._filename = filename
        self._content_type = content_type
    
    def read(self, size: int = -1) -> bytes:
        return self._data[:size] if size > 0 else self._data
    
    async def read_async(self, size: int = -1) -> bytes:
        return self.read(size)
    
    @property
    def filename(self) -> str:
        return self._filename
    
    @property
    def content_type(self) -> str:
        return self._content_type
    
    @property
    def size(self) -> int:
        return len(self._data)


class ChartGenerationService(LoggingMixin):
    """Servicio para generar gráficos comparativos de compañías."""
    
    def __init__(self, file_upload_service: FileUploadService):
        super().__init__()
        self.file_upload_service = file_upload_service
    
    async def generate_companies_comparison_charts(
        self,
        companies_data: List[Dict[str, Any]],
        session_id: str,
        current_user: UserBaseResponseDTO
    ) -> List[str]:
        """
        Genera múltiples gráficos comparando las compañías y retorna las URLs de las imágenes.
        
        Args:
            companies_data: Lista de datos de compañías con métricas
            session_id: ID de la sesión
            current_user: Usuario actual
            
        Returns:
            Lista de URLs de imágenes de los gráficos generados
        """
        try:
            if len(companies_data) < 2:
                self.logger.warning("Necesitamos al menos 2 compañías para generar gráficos comparativos")
                return []
            
            chart_urls = []
            
            # Preparar datos para pandas
            df = self._prepare_dataframe(companies_data)
            
            if df.empty:
                self.logger.warning("No hay datos suficientes para generar gráficos")
                return []
            
            # Generar diferentes tipos de gráficos
            chart_generators = [
                self._generate_risk_comparison_chart,
                self._generate_financial_metrics_chart,
                self._generate_company_overview_chart,
                self._generate_sector_distribution_chart
            ]
            
            for i, generator in enumerate(chart_generators):
                try:
                    chart_data = generator(df, companies_data)
                    if chart_data:
                        chart_file = ChartFile(
                            data=chart_data,
                            filename=f"chart_comparison_{i+1}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
                        )
                        
                        # Subir usando el servicio existente
                        file_entity = await self.file_upload_service.execute(
                            session_id=session_id,
                            current_user=current_user,
                            file=chart_file,
                            subfolder="charts"
                        )
                        
                        chart_urls.append(file_entity.url)
                        self.logger.info(f"Gráfico generado y subido: {file_entity.url}")
                        
                except Exception as e:
                    self.logger.error(f"Error generando gráfico {i+1}: {e}")
                    continue
            
            return chart_urls
            
        except Exception as e:
            self.logger.error(f"Error en generate_companies_comparison_charts: {e}")
            return []
    
    def _prepare_dataframe(self, companies_data: List[Dict[str, Any]]) -> pd.DataFrame:
        """Prepara un DataFrame con los datos de las compañías."""
        try:
            # Extraer métricas principales
            processed_data = []
            
            for company in companies_data:
                row = {
                    'tax_id': company.get('tax_id', 'N/A'),
                    'business_name': company.get('business_name', 'N/A')[:30],  # Truncar nombre largo
                    'legal_status': company.get('legal_status', 'N/A'),
                    'company_type': company.get('company_type', 'N/A'),
                    'ciiu': company.get('ciiu', 'N/A'),
                    'risk_score': self._extract_risk_score(company),
                    'incorporation_date': company.get('incorporation_date'),
                    'years_active': self._calculate_years_active(company.get('incorporation_date')),
                    'sector': self._extract_sector(company.get('ciiu', '')),
                }
                
                # Agregar métricas adicionales si existen
                additional = company.get('additional', {})
                if isinstance(additional, dict):
                    row.update({
                        'employees': additional.get('employees'),
                        'annual_revenue': additional.get('annual_revenue'),
                        'assets': additional.get('assets'),
                    })
                
                processed_data.append(row)
            
            return pd.DataFrame(processed_data)
            
        except Exception as e:
            self.logger.error(f"Error preparando DataFrame: {e}")
            return pd.DataFrame()
    
    def _extract_risk_score(self, company: Dict[str, Any]) -> float:
        """Extrae o calcula un score de riesgo."""
        # Buscar en diferentes lugares posibles
        risk_data = company.get('risk_scoring', {})
        if isinstance(risk_data, dict):
            score = risk_data.get('total_score') or risk_data.get('score')
            if score is not None:
                return float(score)
        
        # Score alternativo basado en antigüedad y estado
        score = 50.0  # Score neutro base
        
        # Ajustar por estado legal
        status = company.get('legal_status', '').lower()
        if 'activa' in status or 'active' in status:
            score += 20
        elif 'disuelta' in status or 'inactive' in status:
            score -= 30
        
        # Ajustar por antigüedad
        years = self._calculate_years_active(company.get('incorporation_date'))
        if years:
            if years > 10:
                score += 15
            elif years > 5:
                score += 10
            elif years < 2:
                score -= 10
        
        return max(0, min(100, score))
    
    def _calculate_years_active(self, incorporation_date: Optional[str]) -> Optional[int]:
        """Calcula años de actividad desde la fecha de constitución."""
        if not incorporation_date:
            return None
        
        try:
            # Intentar varios formatos de fecha
            for fmt in ['%Y-%m-%d', '%d/%m/%Y', '%Y']:
                try:
                    date_obj = datetime.strptime(str(incorporation_date), fmt)
                    years = (datetime.now() - date_obj).days / 365.25
                    return int(years)
                except ValueError:
                    continue
        except Exception:
            pass
        
        return None
    
    def _extract_sector(self, ciiu: str) -> str:
        """Extrae sector general desde código CIIU."""
        if not ciiu:
            return 'No especificado'
        
        ciiu_str = str(ciiu)[:2]  # Primeros 2 dígitos
        
        # Mapeo básico de sectores según CIIU
        sector_map = {
            '01': 'Agricultura', '02': 'Agricultura', '03': 'Agricultura',
            '05': 'Minería', '06': 'Minería', '07': 'Minería', '08': 'Minería', '09': 'Minería',
            '10': 'Manufactura', '11': 'Manufactura', '12': 'Manufactura', '13': 'Manufactura',
            '14': 'Manufactura', '15': 'Manufactura', '16': 'Manufactura', '17': 'Manufactura',
            '18': 'Manufactura', '19': 'Manufactura', '20': 'Manufactura', '21': 'Manufactura',
            '22': 'Manufactura', '23': 'Manufactura', '24': 'Manufactura', '25': 'Manufactura',
            '26': 'Manufactura', '27': 'Manufactura', '28': 'Manufactura', '29': 'Manufactura',
            '30': 'Manufactura', '31': 'Manufactura', '32': 'Manufactura', '33': 'Manufactura',
            '35': 'Energía', '36': 'Energía', '37': 'Energía', '38': 'Energía', '39': 'Energía',
            '41': 'Construcción', '42': 'Construcción', '43': 'Construcción',
            '45': 'Comercio', '46': 'Comercio', '47': 'Comercio',
            '49': 'Transporte', '50': 'Transporte', '51': 'Transporte', '52': 'Transporte', '53': 'Transporte',
            '55': 'Turismo', '56': 'Turismo',
            '58': 'Servicios', '59': 'Servicios', '60': 'Servicios', '61': 'Servicios', '62': 'Servicios',
            '63': 'Servicios', '64': 'Servicios', '65': 'Servicios', '66': 'Servicios',
            '68': 'Inmobiliario', '69': 'Servicios', '70': 'Servicios', '71': 'Servicios',
            '72': 'Servicios', '73': 'Servicios', '74': 'Servicios', '75': 'Servicios',
            '77': 'Servicios', '78': 'Servicios', '79': 'Servicios', '80': 'Servicios',
            '81': 'Servicios', '82': 'Servicios',
            '84': 'Público', '85': 'Educación', '86': 'Salud', '87': 'Salud', '88': 'Salud',
            '90': 'Entretenimiento', '91': 'Entretenimiento', '92': 'Entretenimiento', '93': 'Entretenimiento',
            '94': 'Servicios', '95': 'Servicios', '96': 'Servicios'
        }
        
        return sector_map.get(ciiu_str, 'Otros')
    
    def _generate_risk_comparison_chart(self, df: pd.DataFrame, companies_data: List[Dict]) -> Optional[bytes]:
        """Genera gráfico de comparación de riesgo."""
        try:
            fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6))
            
            # Gráfico de barras - Risk Score
            colors = sns.color_palette("RdYlGn_r", len(df))
            bars = ax1.bar(range(len(df)), df['risk_score'], color=colors)
            ax1.set_xlabel('Compañías')
            ax1.set_ylabel('Score de Riesgo')
            ax1.set_title('Comparación de Scores de Riesgo')
            ax1.set_xticks(range(len(df)))
            ax1.set_xticklabels(df['business_name'], rotation=45, ha='right')
            
            # Añadir valores en las barras
            for bar, score in zip(bars, df['risk_score']):
                height = bar.get_height()
                ax1.text(bar.get_x() + bar.get_width()/2., height + 1,
                        f'{score:.1f}', ha='center', va='bottom')
            
            # Gráfico de dispersión - Riesgo vs Años activos
            valid_years = df.dropna(subset=['years_active'])
            if len(valid_years) >= 2:
                scatter = ax2.scatter(valid_years['years_active'], valid_years['risk_score'], 
                                    c=valid_years['risk_score'], cmap='RdYlGn_r', s=100, alpha=0.7)
                ax2.set_xlabel('Años de Actividad')
                ax2.set_ylabel('Score de Riesgo')
                ax2.set_title('Riesgo vs Experiencia')
                
                # Añadir nombres de empresas
                for idx, row in valid_years.iterrows():
                    ax2.annotate(row['business_name'][:20], 
                               (row['years_active'], row['risk_score']),
                               xytext=(5, 5), textcoords='offset points', fontsize=8)
                
                plt.colorbar(scatter, ax=ax2, label='Score de Riesgo')
            else:
                ax2.text(0.5, 0.5, 'Datos insuficientes\npara análisis de experiencia', 
                        ha='center', va='center', transform=ax2.transAxes, fontsize=12)
                ax2.set_title('Riesgo vs Experiencia')
            
            plt.tight_layout()
            
            # Convertir a bytes
            buffer = io.BytesIO()
            plt.savefig(buffer, format='png', dpi=300, bbox_inches='tight')
            buffer.seek(0)
            chart_data = buffer.getvalue()
            plt.close(fig)
            
            return chart_data
            
        except Exception as e:
            self.logger.error(f"Error generando gráfico de riesgo: {e}")
            return None
    
    def _generate_financial_metrics_chart(self, df: pd.DataFrame, companies_data: List[Dict]) -> Optional[bytes]:
        """Genera gráfico de métricas financieras."""
        try:
            # Verificar si hay datos financieros
            financial_cols = ['annual_revenue', 'assets', 'employees']
            has_financial_data = any(col in df.columns and not df[col].isna().all() for col in financial_cols)
            
            if not has_financial_data:
                # Generar gráfico de sectores y tipos de empresa
                fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6))
                
                # Distribución por sector
                sector_counts = df['sector'].value_counts()
                if len(sector_counts) > 0:
                    ax1.pie(sector_counts.values, labels=sector_counts.index, autopct='%1.1f%%', startangle=90)
                    ax1.set_title('Distribución por Sector')
                
                # Distribución por tipo de empresa
                type_counts = df['company_type'].value_counts()
                if len(type_counts) > 0:
                    ax2.pie(type_counts.values, labels=type_counts.index, autopct='%1.1f%%', startangle=90)
                    ax2.set_title('Distribución por Tipo')
                
                plt.tight_layout()
            else:
                # Gráficos financieros
                fig, axes = plt.subplots(2, 2, figsize=(15, 12))
                axes = axes.flatten()
                
                plot_idx = 0
                
                # Revenue comparison
                if 'annual_revenue' in df.columns and not df['annual_revenue'].isna().all():
                    valid_revenue = df.dropna(subset=['annual_revenue'])
                    axes[plot_idx].bar(range(len(valid_revenue)), valid_revenue['annual_revenue'])
                    axes[plot_idx].set_title('Ingresos Anuales')
                    axes[plot_idx].set_xticks(range(len(valid_revenue)))
                    axes[plot_idx].set_xticklabels(valid_revenue['business_name'], rotation=45, ha='right')
                    plot_idx += 1
                
                # Assets comparison
                if 'assets' in df.columns and not df['assets'].isna().all():
                    valid_assets = df.dropna(subset=['assets'])
                    axes[plot_idx].bar(range(len(valid_assets)), valid_assets['assets'])
                    axes[plot_idx].set_title('Activos')
                    axes[plot_idx].set_xticks(range(len(valid_assets)))
                    axes[plot_idx].set_xticklabels(valid_assets['business_name'], rotation=45, ha='right')
                    plot_idx += 1
                
                # Employees comparison
                if 'employees' in df.columns and not df['employees'].isna().all():
                    valid_employees = df.dropna(subset=['employees'])
                    axes[plot_idx].bar(range(len(valid_employees)), valid_employees['employees'])
                    axes[plot_idx].set_title('Número de Empleados')
                    axes[plot_idx].set_xticks(range(len(valid_employees)))
                    axes[plot_idx].set_xticklabels(valid_employees['business_name'], rotation=45, ha='right')
                    plot_idx += 1
                
                # Risk vs Revenue scatter (if both available)
                if ('annual_revenue' in df.columns and 'risk_score' in df.columns and 
                    not df['annual_revenue'].isna().all()):
                    valid_both = df.dropna(subset=['annual_revenue', 'risk_score'])
                    if len(valid_both) > 1:
                        axes[plot_idx].scatter(valid_both['annual_revenue'], valid_both['risk_score'])
                        axes[plot_idx].set_xlabel('Ingresos Anuales')
                        axes[plot_idx].set_ylabel('Score de Riesgo')
                        axes[plot_idx].set_title('Riesgo vs Ingresos')
                        plot_idx += 1
                
                # Ocultar ejes no utilizados
                for i in range(plot_idx, len(axes)):
                    axes[i].set_visible(False)
                
                plt.tight_layout()
            
            # Convertir a bytes
            buffer = io.BytesIO()
            plt.savefig(buffer, format='png', dpi=300, bbox_inches='tight')
            buffer.seek(0)
            chart_data = buffer.getvalue()
            plt.close(fig)
            
            return chart_data
            
        except Exception as e:
            self.logger.error(f"Error generando gráfico financiero: {e}")
            return None
    
    def _generate_company_overview_chart(self, df: pd.DataFrame, companies_data: List[Dict]) -> Optional[bytes]:
        """Genera gráfico de overview general de las compañías."""
        try:
            fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(16, 12))
            
            # 1. Comparación de años activos
            years_data = df.dropna(subset=['years_active'])
            if len(years_data) > 0:
                colors = plt.cm.viridis(np.linspace(0, 1, len(years_data)))
                bars = ax1.bar(range(len(years_data)), years_data['years_active'], color=colors)
                ax1.set_xlabel('Compañías')
                ax1.set_ylabel('Años de Actividad')
                ax1.set_title('Experiencia en el Mercado')
                ax1.set_xticks(range(len(years_data)))
                ax1.set_xticklabels(years_data['business_name'], rotation=45, ha='right')
                
                for bar, years in zip(bars, years_data['years_active']):
                    height = bar.get_height()
                    ax1.text(bar.get_x() + bar.get_width()/2., height + 0.5,
                            f'{int(years)}', ha='center', va='bottom')
            else:
                ax1.text(0.5, 0.5, 'Datos de constitución\nno disponibles', 
                        ha='center', va='center', transform=ax1.transAxes)
            
            # 2. Estado legal
            status_counts = df['legal_status'].value_counts()
            if len(status_counts) > 0:
                colors = plt.cm.Set3(np.linspace(0, 1, len(status_counts)))
                ax2.pie(status_counts.values, labels=status_counts.index, autopct='%1.1f%%', 
                       colors=colors, startangle=90)
                ax2.set_title('Distribución por Estado Legal')
            
            # 3. Matriz de riesgo vs experiencia (heatmap style)
            if len(df) >= 2:
                # Crear categorías para el heatmap
                df_copy = df.copy()
                df_copy['risk_category'] = pd.cut(df_copy['risk_score'], bins=3, labels=['Bajo', 'Medio', 'Alto'])
                
                if not df_copy['years_active'].isna().all():
                    df_copy['experience_category'] = pd.cut(df_copy['years_active'], 
                                                           bins=3, labels=['Nuevo', 'Medio', 'Experimentado'])
                    
                    # Crear tabla de contingencia
                    contingency = pd.crosstab(df_copy['experience_category'], df_copy['risk_category'])
                    if not contingency.empty:
                        sns.heatmap(contingency, annot=True, fmt='d', ax=ax3, cmap='YlOrRd')
                        ax3.set_title('Matriz Experiencia vs Riesgo')
                        ax3.set_ylabel('Experiencia')
                        ax3.set_xlabel('Nivel de Riesgo')
                    else:
                        ax3.text(0.5, 0.5, 'Datos insuficientes\npara matriz', 
                               ha='center', va='center', transform=ax3.transAxes)
                else:
                    ax3.text(0.5, 0.5, 'Datos de experiencia\nno disponibles', 
                           ha='center', va='center', transform=ax3.transAxes)
            else:
                ax3.text(0.5, 0.5, 'Mínimo 2 compañías\nnecesarias', 
                       ha='center', va='center', transform=ax3.transAxes)
            
            # 4. Ranking de empresas por score
            df_sorted = df.sort_values('risk_score', ascending=True)
            colors = plt.cm.RdYlGn(np.linspace(0.2, 0.8, len(df_sorted)))
            
            y_pos = range(len(df_sorted))
            bars = ax4.barh(y_pos, df_sorted['risk_score'], color=colors)
            ax4.set_yticks(y_pos)
            ax4.set_yticklabels(df_sorted['business_name'])
            ax4.set_xlabel('Score de Riesgo')
            ax4.set_title('Ranking por Riesgo (Mejor a Peor)')
            
            # Añadir valores
            for i, (bar, score) in enumerate(zip(bars, df_sorted['risk_score'])):
                width = bar.get_width()
                ax4.text(width + 1, bar.get_y() + bar.get_height()/2,
                        f'{score:.1f}', ha='left', va='center')
            
            plt.tight_layout()
            
            # Convertir a bytes
            buffer = io.BytesIO()
            plt.savefig(buffer, format='png', dpi=300, bbox_inches='tight')
            buffer.seek(0)
            chart_data = buffer.getvalue()
            plt.close(fig)
            
            return chart_data
            
        except Exception as e:
            self.logger.error(f"Error generando gráfico de overview: {e}")
            return None
    
    def _generate_sector_distribution_chart(self, df: pd.DataFrame, companies_data: List[Dict]) -> Optional[bytes]:
        """Genera gráfico de distribución por sectores."""
        try:
            fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(16, 12))
            
            # 1. Distribución por sector (pie chart)
            sector_counts = df['sector'].value_counts()
            if len(sector_counts) > 0:
                colors = plt.cm.Set3(np.linspace(0, 1, len(sector_counts)))
                ax1.pie(sector_counts.values, labels=sector_counts.index, autopct='%1.1f%%', 
                       colors=colors, startangle=90)
                ax1.set_title('Distribución por Sector Económico')
            
            # 2. Risk score promedio por sector
            sector_risk = df.groupby('sector')['risk_score'].mean()
            if len(sector_risk) > 0:
                colors = plt.cm.viridis(np.linspace(0, 1, len(sector_risk)))
                bars = ax2.bar(range(len(sector_risk)), sector_risk.values, color=colors)
                ax2.set_xlabel('Sectores')
                ax2.set_ylabel('Risk Score Promedio')
                ax2.set_title('Riesgo Promedio por Sector')
                ax2.set_xticks(range(len(sector_risk)))
                ax2.set_xticklabels(sector_risk.index, rotation=45, ha='right')
                
                for bar, score in zip(bars, sector_risk.values):
                    height = bar.get_height()
                    ax2.text(bar.get_x() + bar.get_width()/2., height + 0.5,
                            f'{score:.1f}', ha='center', va='bottom')
            
            # 3. Antigüedad promedio por sector
            sector_years = df.dropna(subset=['years_active']).groupby('sector')['years_active'].mean()
            if len(sector_years) > 0:
                colors = plt.cm.plasma(np.linspace(0, 1, len(sector_years)))
                bars = ax3.bar(range(len(sector_years)), sector_years.values, color=colors)
                ax3.set_xlabel('Sectores')
                ax3.set_ylabel('Años Promedio de Actividad')
                ax3.set_title('Experiencia Promedio por Sector')
                ax3.set_xticks(range(len(sector_years)))
                ax3.set_xticklabels(sector_years.index, rotation=45, ha='right')
                
                for bar, years in zip(bars, sector_years.values):
                    height = bar.get_height()
                    ax3.text(bar.get_x() + bar.get_width()/2., height + 0.5,
                            f'{years:.1f}', ha='center', va='bottom')
            else:
                ax3.text(0.5, 0.5, 'Datos de antigüedad\nno disponibles', 
                       ha='center', va='center', transform=ax3.transAxes)
            
            # 4. Scatter plot sector vs riesgo (con nombres)
            if len(df) > 0:
                sectors_unique = df['sector'].unique()
                colors = plt.cm.tab10(np.linspace(0, 1, len(sectors_unique)))
                sector_color_map = dict(zip(sectors_unique, colors))
                
                for sector in sectors_unique:
                    sector_data = df[df['sector'] == sector]
                    ax4.scatter(sector_data.index, sector_data['risk_score'], 
                              label=sector, color=sector_color_map[sector], s=100, alpha=0.7)
                
                ax4.set_xlabel('Compañías')
                ax4.set_ylabel('Risk Score')
                ax4.set_title('Risk Score por Compañía y Sector')
                ax4.set_xticks(range(len(df)))
                ax4.set_xticklabels(df['business_name'], rotation=45, ha='right')
                ax4.legend(bbox_to_anchor=(1.05, 1), loc='upper left')
            
            plt.tight_layout()
            
            # Convertir a bytes
            buffer = io.BytesIO()
            plt.savefig(buffer, format='png', dpi=300, bbox_inches='tight')
            buffer.seek(0)
            chart_data = buffer.getvalue()
            plt.close(fig)
            
            return chart_data
            
        except Exception as e:
            self.logger.error(f"Error generando gráfico de sectores: {e}")
            return None


__all__ = ["ChartGenerationService", "ChartFile"]
